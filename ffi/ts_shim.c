#if defined(__linux__) && !defined(_POSIX_C_SOURCE)
#define _POSIX_C_SOURCE 200809L
#endif

/*
 * Thin C bridge between Blood and dynamically loaded tree-sitter grammars.
 *
 * The tree-sitter runtime is linked into bldiff from vendor/tree-sitter; grammar
 * plugins are tiny shared libraries exporting only `tree_sitter_<name>()` (the
 * generated parser.c/scanner.c, no runtime). The shim dlopens a plugin (caching
 * loaded handles by path+symbol and file stamp), parses UTF-8 source, and
 * returns a compact little-endian node blob:
 *
 *   bytes 0..4   "BTS2"
 *   bytes 4..8   node count (u32)
 *   bytes 8..12  root has_error flag (u32, bit 0)
 *   bytes 12..16 reserved
 *   then count * 48-byte records:
 *     start_line, end_line, depth, flags, start_col, end_col,
 *     kind_off, kind_len, field_off, field_len, text_off, text_len (all u32)
 *   then the string pool (offsets are relative to the pool start).
 *
 * Lines are 1-based inclusive; columns are 0-based byte offsets; depth counts
 * named nodes only (root = 0). flags: bit 0 error/missing, bit 1 has_error,
 * bit 2 anonymous word leaf (keywords), bit 3 leaf node (for syntax spans).
 * String/text copies are capped so a pathological source cannot blow up the
 * bridge; anchor extraction only needs node kinds, fields, names, and ranges.
 */
#include "tree_sitter/api.h"

#include <stdint.h>
#include <stddef.h>
#include <stdlib.h>
#include <string.h>
#include <stdio.h>
#include <sys/stat.h>

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#else
#include <dlfcn.h>
#endif

#define SHIM_ABI_VERSION 2u
#define MAX_TEXT_BYTES 128u
#define MAX_WALK_DEPTH 512u
#define ERR_CAP 512u
#define MAX_CACHED_PLUGINS 64u

typedef struct {
    uint8_t *data;
    size_t len;
    size_t cap;
} ByteBuf;

typedef struct {
    uint32_t start_line;
    uint32_t end_line;
    uint32_t depth;
    uint32_t flags;
    uint32_t start_col;
    uint32_t end_col;
    uint32_t kind_off;
    uint32_t kind_len;
    uint32_t field_off;
    uint32_t field_len;
    uint32_t text_off;
    uint32_t text_len;
} NodeRec;

typedef struct {
    NodeRec *recs;
    size_t count;
    size_t cap;
    ByteBuf pool;
    int oom;
} Builder;

typedef struct {
    uint8_t *data;
    size_t len;
    int ok;
    int has_error;
    char err[ERR_CAP];
} ParseResult;

static void put_u32_le(uint8_t *p, uint32_t v) {
    p[0] = (uint8_t)(v & 0xffu);
    p[1] = (uint8_t)((v >> 8u) & 0xffu);
    p[2] = (uint8_t)((v >> 16u) & 0xffu);
    p[3] = (uint8_t)((v >> 24u) & 0xffu);
}

static int buf_reserve(ByteBuf *b, size_t extra) {
    if (extra > SIZE_MAX - b->len) return 0;
    size_t need = b->len + extra;
    if (need <= b->cap) return 1;
    size_t cap = b->cap ? b->cap : 256u;
    while (cap < need) {
        if (cap > SIZE_MAX / 2u) { cap = need; break; }
        cap *= 2u;
    }
    uint8_t *next = (uint8_t *)realloc(b->data, cap);
    if (!next) return 0;
    b->data = next;
    b->cap = cap;
    return 1;
}

static int buf_append(ByteBuf *b, const void *src, size_t len) {
    if (len == 0u) return 1;
    if (!buf_reserve(b, len)) return 0;
    memcpy(b->data + b->len, src, len);
    b->len += len;
    return 1;
}

static uint32_t buf_append_str(ByteBuf *b, const char *s, size_t len, int *ok) {
    if (!*ok) return 0u;
    if (b->len > UINT32_MAX || len > UINT32_MAX - b->len) {
        *ok = 0;
        return 0u;
    }
    uint32_t off = (uint32_t)b->len;
    if (!buf_append(b, s, len)) {
        *ok = 0;
        return 0u;
    }
    return off;
}

static void set_err(char *dst, const char *msg) {
    if (!msg) msg = "unknown error";
    snprintf(dst, ERR_CAP, "%s", msg);
}

static char *dup_cstr(const uint8_t *p, size_t len) {
    char *out = (char *)malloc(len + 1u);
    if (!out) return NULL;
    if (len) memcpy(out, p, len);
    out[len] = '\0';
    return out;
}

static int push_rec(Builder *b, NodeRec rec) {
    if (b->oom) return 0;
    if (b->count == b->cap) {
        size_t cap = b->cap ? b->cap * 2u : 64u;
        if (cap < b->cap || cap > SIZE_MAX / sizeof(NodeRec)) {
            b->oom = 1;
            return 0;
        }
        NodeRec *next = (NodeRec *)realloc(b->recs, cap * sizeof(NodeRec));
        if (!next) {
            b->oom = 1;
            return 0;
        }
        b->recs = next;
        b->cap = cap;
    }
    b->recs[b->count++] = rec;
    return 1;
}

static int kind_is_word(const char *kind) {
    if (!kind || kind[0] == '\0') return 0;
    for (const char *p = kind; *p; p++) {
        unsigned char c = (unsigned char)*p;
        int ok = (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '_';
        if (!ok) return 0;
    }
    return 1;
}

static int kind_wants_text(const char *kind, const char *field) {
    if (field && (strcmp(field, "name") == 0 || strcmp(field, "type") == 0 ||
                  strcmp(field, "trait") == 0 || strcmp(field, "declarator") == 0)) {
        return 1;
    }
    if (!kind) return 0;
    if (strstr(kind, "identifier") != NULL) return 1;
    if (strcmp(kind, "string") == 0) return 1;
    return 0;
}

static uint32_t inclusive_end_line(TSPoint start, TSPoint end) {
    uint32_t line = end.row + (end.column > 0u ? 1u : 0u);
    uint32_t start_line = start.row + 1u;
    if (line < start_line) line = start_line;
    return line;
}

static void walk_node(
    TSNode node,
    const char *field,
    uint32_t depth,
    const uint8_t *src,
    size_t src_len,
    Builder *b
) {
    if (b->oom || depth > MAX_WALK_DEPTH) return;
    uint32_t child_depth = depth;
    int named = ts_node_is_named(node) ? 1 : 0;
    int leaf = ts_node_child_count(node) == 0u ? 1 : 0;
    const char *kind = ts_node_type(node);
    int anon_word = (!named && leaf && kind_is_word(kind)) ? 1 : 0;
    if (named || anon_word) {
        if (kind && kind[0] != '\0') {
            TSPoint sp = ts_node_start_point(node);
            TSPoint ep = ts_node_end_point(node);
            uint32_t start_line = sp.row + 1u;
            uint32_t end_line = inclusive_end_line(sp, ep);
            uint32_t flags = 0u;
            if (ts_node_is_error(node) || ts_node_is_missing(node)) flags |= 1u;
            if (ts_node_has_error(node)) flags |= 2u;
            if (anon_word) flags |= 4u;
            if (leaf) flags |= 8u;

            int ok = 1;
            uint32_t kind_off = buf_append_str(&b->pool, kind, strlen(kind), &ok);
            uint32_t kind_len = (uint32_t)strlen(kind);
            const char *f = field ? field : "";
            uint32_t field_off = buf_append_str(&b->pool, f, strlen(f), &ok);
            uint32_t field_len = (uint32_t)strlen(f);
            uint32_t text_off = 0u;
            uint32_t text_len = 0u;
            if (kind_wants_text(kind, field)) {
                uint32_t sb = ts_node_start_byte(node);
                uint32_t eb = ts_node_end_byte(node);
                if (sb < src_len && eb > sb) {
                    size_t max_eb = (size_t)eb;
                    if (max_eb > src_len) max_eb = src_len;
                    size_t len = max_eb - (size_t)sb;
                    if (len > MAX_TEXT_BYTES) len = MAX_TEXT_BYTES;
                    text_off = buf_append_str(&b->pool, (const char *)(src + sb), len, &ok);
                    text_len = (uint32_t)len;
                }
            }
            if (!ok) {
                b->oom = 1;
                return;
            }
            NodeRec rec;
            rec.start_line = start_line;
            rec.end_line = end_line;
            rec.depth = depth;
            rec.flags = flags;
            rec.start_col = sp.column;
            rec.end_col = ep.column;
            rec.kind_off = kind_off;
            rec.kind_len = kind_len;
            rec.field_off = field_off;
            rec.field_len = field_len;
            rec.text_off = text_off;
            rec.text_len = text_len;
            push_rec(b, rec);
        }
        child_depth = depth + 1u;
    }

    TSTreeCursor cursor = ts_tree_cursor_new(node);
    if (ts_tree_cursor_goto_first_child(&cursor)) {
        do {
            TSNode child = ts_tree_cursor_current_node(&cursor);
            const char *cf = ts_tree_cursor_current_field_name(&cursor);
            walk_node(child, cf, child_depth, src, src_len, b);
        } while (!b->oom && ts_tree_cursor_goto_next_sibling(&cursor));
    }
    ts_tree_cursor_delete(&cursor);
}

static void result_fail(ParseResult *r, const char *msg) {
    r->ok = 0;
    r->has_error = 0;
    set_err(r->err, msg);
}

typedef struct {
    char *path;
    char *symbol;
    uint64_t mtime_sec;
    uint64_t mtime_nsec;
    uint64_t size;
    void *handle;
    const TSLanguage *lang;
} CachedPlugin;

static CachedPlugin g_cached_plugins[MAX_CACHED_PLUGINS];

static int plugin_file_stamp(const char *path, uint64_t *mtime_sec, uint64_t *mtime_nsec, uint64_t *size) {
#ifdef _WIN32
    struct _stat64 st;
    if (_stat64(path, &st) != 0) return 0;
    *mtime_sec = (uint64_t)st.st_mtime;
    *mtime_nsec = (uint64_t)st.st_ctime;
#else
    struct stat st;
    if (stat(path, &st) != 0) return 0;
#if defined(__APPLE__)
    *mtime_sec = (uint64_t)st.st_mtimespec.tv_sec;
    *mtime_nsec = (uint64_t)st.st_mtimespec.tv_nsec;
#elif defined(__linux__)
    *mtime_sec = (uint64_t)st.st_mtim.tv_sec;
    *mtime_nsec = (uint64_t)st.st_mtim.tv_nsec;
#else
    *mtime_sec = (uint64_t)st.st_mtime;
    *mtime_nsec = (uint64_t)st.st_ctime;
#endif
#endif
    *size = (uint64_t)st.st_size;
    return 1;
}

static void plugin_handle_close(void *handle) {
    if (!handle) return;
#ifdef _WIN32
    FreeLibrary((HMODULE)handle);
#else
    dlclose(handle);
#endif
}

static void cached_plugin_clear(CachedPlugin *entry) {
    if (!entry) return;
    plugin_handle_close(entry->handle);
    free(entry->path);
    free(entry->symbol);
    memset(entry, 0, sizeof(*entry));
}

uint32_t bldiff_ts_abi_version(void) {
    return SHIM_ABI_VERSION;
}

uint64_t bldiff_ts_parse(
    const uint8_t *path,
    uint64_t path_len,
    const uint8_t *sym,
    uint64_t sym_len,
    const uint8_t *src,
    uint64_t src_len
) {
    ParseResult *r = (ParseResult *)calloc(1u, sizeof(ParseResult));
    if (!r) return 0u;
    if (src_len > UINT32_MAX) {
        result_fail(r, "source too large for tree-sitter");
        return (uint64_t)(uintptr_t)r;
    }
    char *path_z = dup_cstr(path ? path : (const uint8_t *)"", (size_t)path_len);
    char *sym_z = dup_cstr(sym ? sym : (const uint8_t *)"", (size_t)sym_len);
    if (!path_z || !sym_z) {
        free(path_z);
        free(sym_z);
        result_fail(r, "out of memory");
        return (uint64_t)(uintptr_t)r;
    }

    const TSLanguage *lang = NULL;
    void *dl = NULL;
    int cached = 0;

    uint64_t mtime_sec = 0u;
    uint64_t mtime_nsec = 0u;
    uint64_t size = 0u;
    int have_stamp = plugin_file_stamp(path_z, &mtime_sec, &mtime_nsec, &size);
    int cache_slot = -1;
    int can_cache = have_stamp ? 1 : 0;
    if (have_stamp) {
        for (size_t i = 0; i < MAX_CACHED_PLUGINS; i++) {
            CachedPlugin *e = &g_cached_plugins[i];
            if (!e->path) {
                if (cache_slot < 0) cache_slot = (int)i;
                continue;
            }
            if (strcmp(e->path, path_z) == 0) {
                if (e->mtime_sec == mtime_sec && e->mtime_nsec == mtime_nsec && e->size == size
                    && e->symbol && strcmp(e->symbol, sym_z) == 0) {
                    lang = e->lang;
                    cached = 1;
                } else if (e->mtime_sec != mtime_sec || e->mtime_nsec != mtime_nsec || e->size != size) {
                    cached_plugin_clear(e);
                    if (cache_slot < 0) cache_slot = (int)i;
                } else {
                    can_cache = 0;
                }
                break;
            }
        }
        if (!cached && cache_slot < 0) can_cache = 0;
    }

    if (cached) {
        free(path_z);
        free(sym_z);
    } else {
        char *cache_path = NULL;
        char *cache_symbol = NULL;
        if (can_cache && cache_slot >= 0) {
            cache_path = dup_cstr((const uint8_t *)path_z, strlen(path_z));
            cache_symbol = dup_cstr((const uint8_t *)sym_z, strlen(sym_z));
            if (!cache_path || !cache_symbol) {
                free(cache_path);
                free(cache_symbol);
                cache_path = NULL;
                cache_symbol = NULL;
                can_cache = 0;
            }
        }
        void *sym_addr = NULL;
#ifdef _WIN32
        dl = (void *)LoadLibraryA(path_z);
        if (!dl) {
            result_fail(r, "could not load grammar plugin");
            free(cache_path);
            free(cache_symbol);
            free(path_z);
            free(sym_z);
            return (uint64_t)(uintptr_t)r;
        }
        FARPROC proc = GetProcAddress((HMODULE)dl, sym_z);
        if (!proc) {
            result_fail(r, "grammar plugin does not export the expected language symbol");
            plugin_handle_close(dl);
            free(cache_path);
            free(cache_symbol);
            free(path_z);
            free(sym_z);
            return (uint64_t)(uintptr_t)r;
        }
        memcpy(&sym_addr, &proc, sizeof(sym_addr));
#else
        dlerror();
        dl = dlopen(path_z, RTLD_NOW | RTLD_LOCAL);
        if (!dl) {
            char msg[ERR_CAP];
            const char *e = dlerror();
            snprintf(msg, sizeof(msg), "could not load grammar plugin '%s': %s", path_z, e ? e : "dlopen failed");
            result_fail(r, msg);
            free(cache_path);
            free(cache_symbol);
            free(path_z);
            free(sym_z);
            return (uint64_t)(uintptr_t)r;
        }
        dlerror();
        sym_addr = dlsym(dl, sym_z);
        const char *de = dlerror();
        if (de || !sym_addr) {
            char msg[ERR_CAP];
            snprintf(msg, sizeof(msg), "grammar plugin '%s' has no symbol '%s'", path_z, sym_z);
            result_fail(r, msg);
            plugin_handle_close(dl);
            free(cache_path);
            free(cache_symbol);
            free(path_z);
            free(sym_z);
            return (uint64_t)(uintptr_t)r;
        }
#endif

        const TSLanguage *(*lang_entry)(void) = NULL;
        memcpy(&lang_entry, &sym_addr, sizeof(lang_entry));
        lang = lang_entry ? lang_entry() : NULL;
        if (!lang) {
            result_fail(r, "grammar language entry returned null");
            plugin_handle_close(dl);
            free(cache_path);
            free(cache_symbol);
            free(path_z);
            free(sym_z);
            return (uint64_t)(uintptr_t)r;
        }
        if (can_cache && cache_slot >= 0) {
            CachedPlugin *e = &g_cached_plugins[cache_slot];
            e->path = cache_path;
            e->symbol = cache_symbol;
            e->mtime_sec = mtime_sec;
            e->mtime_nsec = mtime_nsec;
            e->size = size;
            e->handle = dl;
            e->lang = lang;
            cached = 1;
            cache_path = NULL;
            cache_symbol = NULL;
        }
        free(cache_path);
        free(cache_symbol);
        free(path_z);
        free(sym_z);
    }

    TSParser *parser = ts_parser_new();
    if (!parser) {
        result_fail(r, "could not allocate tree-sitter parser");
    } else if (!ts_parser_set_language(parser, lang)) {
        char msg[ERR_CAP];
        snprintf(msg, sizeof(msg), "grammar ABI %u is not supported by this runtime (expected %u..%u)",
                 ts_language_abi_version(lang), TREE_SITTER_MIN_COMPATIBLE_LANGUAGE_VERSION, TREE_SITTER_LANGUAGE_VERSION);
        result_fail(r, msg);
    } else {
        const char *source = src_len ? (const char *)src : "";
        TSTree *tree = ts_parser_parse_string(parser, NULL, source, (uint32_t)src_len);
        if (!tree) {
            result_fail(r, "tree-sitter parse returned no tree");
        } else {
            TSNode root = ts_tree_root_node(tree);
            Builder b;
            memset(&b, 0, sizeof(b));
            int has_error = ts_node_has_error(root) ? 1 : 0;
            // Error trees are discarded by callers; skip materializing their node blob.
            if (!has_error) {
                walk_node(root, NULL, 0u, (const uint8_t *)source, (size_t)src_len, &b);
            }
            if (b.oom) {
                result_fail(r, "out of memory while collecting syntax nodes");
            } else {
                size_t header_len = 16u;
                size_t rec_len = b.count * 48u;
                if (b.count > (SIZE_MAX - header_len) / 48u ||
                    b.pool.len > SIZE_MAX - header_len - rec_len) {
                    result_fail(r, "syntax node table too large");
                } else {
                    size_t total = header_len + rec_len + b.pool.len;
                    uint8_t *data = (uint8_t *)malloc(total ? total : 1u);
                    if (!data) {
                        result_fail(r, "out of memory for syntax node table");
                    } else {
                        data[0] = 'B';
                        data[1] = 'T';
                        data[2] = 'S';
                        data[3] = '2';
                        put_u32_le(data + 4u, (uint32_t)b.count);
                        put_u32_le(data + 8u, (uint32_t)has_error);
                        put_u32_le(data + 12u, 0u);
                        for (size_t i = 0; i < b.count; i++) {
                            NodeRec rec = b.recs[i];
                            uint8_t *p = data + header_len + i * 48u;
                            put_u32_le(p + 0u, rec.start_line);
                            put_u32_le(p + 4u, rec.end_line);
                            put_u32_le(p + 8u, rec.depth);
                            put_u32_le(p + 12u, rec.flags);
                            put_u32_le(p + 16u, rec.start_col);
                            put_u32_le(p + 20u, rec.end_col);
                            put_u32_le(p + 24u, rec.kind_off);
                            put_u32_le(p + 28u, rec.kind_len);
                            put_u32_le(p + 32u, rec.field_off);
                            put_u32_le(p + 36u, rec.field_len);
                            put_u32_le(p + 40u, rec.text_off);
                            put_u32_le(p + 44u, rec.text_len);
                        }
                        if (b.pool.len) {
                            memcpy(data + header_len + rec_len, b.pool.data, b.pool.len);
                        }
                        r->data = data;
                        r->len = total;
                        r->ok = 1;
                        r->has_error = has_error;
                    }
                }
            }
            free(b.recs);
            free(b.pool.data);
            ts_tree_delete(tree);
        }
    }
    if (parser) ts_parser_delete(parser);
    if (!cached) plugin_handle_close(dl);
    return (uint64_t)(uintptr_t)r;
}

int32_t bldiff_ts_ok(uint64_t handle) {
    ParseResult *r = (ParseResult *)(uintptr_t)handle;
    return (r && r->ok) ? 1 : 0;
}

int32_t bldiff_ts_has_error(uint64_t handle) {
    ParseResult *r = (ParseResult *)(uintptr_t)handle;
    return (r && r->has_error) ? 1 : 0;
}

uint64_t bldiff_ts_len(uint64_t handle) {
    ParseResult *r = (ParseResult *)(uintptr_t)handle;
    return (r && r->ok) ? (uint64_t)r->len : 0u;
}

uint64_t bldiff_ts_err_len(uint64_t handle) {
    ParseResult *r = (ParseResult *)(uintptr_t)handle;
    if (!r || r->ok) return 0u;
    return (uint64_t)strlen(r->err);
}

uint64_t bldiff_ts_copy_data(uint64_t handle, uint8_t *dst, uint64_t cap) {
    ParseResult *r = (ParseResult *)(uintptr_t)handle;
    if (!r || !r->ok || !r->data || !dst) return 0u;
    size_t n = r->len < (size_t)cap ? r->len : (size_t)cap;
    if (n) memcpy(dst, r->data, n);
    return (uint64_t)n;
}

uint64_t bldiff_ts_copy_err(uint64_t handle, uint8_t *dst, uint64_t cap) {
    ParseResult *r = (ParseResult *)(uintptr_t)handle;
    if (!r || r->ok || !dst) return 0u;
    size_t len = strlen(r->err);
    size_t n = len < (size_t)cap ? len : (size_t)cap;
    if (n) memcpy(dst, r->err, n);
    return (uint64_t)n;
}

void bldiff_ts_free(uint64_t handle) {
    ParseResult *r = (ParseResult *)(uintptr_t)handle;
    if (!r) return;
    free(r->data);
    free(r);
}
