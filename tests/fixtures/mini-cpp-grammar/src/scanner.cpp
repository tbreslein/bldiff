#include "tree_sitter/parser.h"

#include <vector>

struct Scanner {
    std::vector<int> marks;
};

extern "C" {

void *tree_sitter_minicpp_external_scanner_create() {
    return new Scanner();
}

void tree_sitter_minicpp_external_scanner_destroy(void *payload) {
    delete static_cast<Scanner *>(payload);
}

unsigned tree_sitter_minicpp_external_scanner_serialize(void *payload, char *buffer) {
    Scanner *s = static_cast<Scanner *>(payload);
    if (s->marks.empty()) return 0u;
    buffer[0] = (char)s->marks.back();
    return 1u;
}

void tree_sitter_minicpp_external_scanner_deserialize(void *payload, const char *buffer, unsigned length) {
    Scanner *s = static_cast<Scanner *>(payload);
    s->marks.clear();
    if (length > 0u) s->marks.push_back((int)buffer[0]);
}

bool tree_sitter_minicpp_external_scanner_scan(void *payload, TSLexer *lexer, const bool *valid_symbols) {
    Scanner *s = static_cast<Scanner *>(payload);
    while (lexer->lookahead == ' ' || lexer->lookahead == '\t' || lexer->lookahead == '\n' || lexer->lookahead == '\r') {
        lexer->advance(lexer, true);
    }
    if (valid_symbols[0] && lexer->lookahead == '!') {
        s->marks.push_back(1);
        lexer->advance(lexer, false);
        lexer->mark_end(lexer);
        return true;
    }
    return false;
}

}
