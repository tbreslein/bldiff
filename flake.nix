{
  description = "bldiff — Blood Line Diff: a terminal diff reviewer for agentic coding loops";

  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";

  outputs =
    { self, nixpkgs }:
    let
      systems = [
        "aarch64-darwin"
        "x86_64-linux"
        "aarch64-linux"
      ];

      version = "0.0.28";
      bldiffVersion = builtins.head (
        builtins.match ".*version: \"([^\"]+)\".*"
          (builtins.replaceStrings [ "\n" ] [ " " ] (builtins.readFile ./package.blood))
      );
      sourceHash = "sha256-zrrGGLIhVESmj6Yd/4zyQJtJrrpoHn4gO2+DwNsaMEE=";

      sources = {
        aarch64-darwin = {
          file = "blood-${version}-macos-arm64.tar.gz";
          hash = "sha256-ZwN/SxPW6OrP2fMg2sKgL59v45MmO+0G0CuigdstnuE=";
        };
        x86_64-linux = {
          file = "blood-${version}-linux-x86_64.tar.gz";
          hash = "sha256-ZyL0jsBAcBdZXAU5aCB3EyOFYHcQ8WV+N2aISmSDNls=";
        };
        aarch64-linux = {
          file = "blood-${version}-linux-arm64.tar.gz";
          hash = "sha256-ZXYQ82osCwQUimUfLxMI9Y7zBOEfKZGkt+CtIgfbG84=";
        };
      };

      bloodSourceFor =
        pkgs:
        pkgs.fetchFromGitHub {
          owner = "anomalyco";
          repo = "blood";
          rev = "v${version}";
          hash = sourceHash;
        };

      mkBlood =
        system: pkgs:
        let
          src = sources.${system};
          lib = pkgs.lib;
          isLinux = pkgs.stdenv.hostPlatform.isLinux;
          bloodSource = bloodSourceFor pkgs;
        in
        pkgs.stdenvNoCC.mkDerivation {
          pname = "blood";
          inherit version;

          src = pkgs.fetchurl {
            url = "https://github.com/anomalyco/blood/releases/download/v${version}/${src.file}";
            hash = src.hash;
          };

          sourceRoot = ".";
          dontConfigure = true;
          dontStrip = true;
          dontFixup = true;

          nativeBuildInputs = [ pkgs.makeWrapper ]
            ++ lib.optionals isLinux [
              pkgs.clang
              pkgs.lld
              pkgs.patchelf
            ];
          buildInputs = lib.optionals isLinux [
            pkgs.glibc
            pkgs.glibc.dev
          ];

          # The release archive's std-store is sealed against the exact binary.
          # On Linux patching the ELF invalidates that seal, so patch before
          # sealing and rebuild std-store from the matching Blood source.
          buildPhase = if isLinux then ''
            runHook preBuild

            work=$TMPDIR/bldiff-blood-build
            mkdir -p "$work/src" "$work/home"
            cp -R ${bloodSource}/. "$work/src/"
            chmod -R u+w "$work/src"

            patchelf --set-interpreter ${pkgs.stdenv.cc.bintools.dynamicLinker} \
              --set-rpath ${pkgs.glibc}/lib ./blood

            blood_bin=$PWD/blood
            (
              cd "$work/src"
              export HOME="$work/home"
              export BLOOD_STD_STORE=0
              export BLOOD_OBJ_CACHE=0
              export BLOOD_CC=${pkgs.clang}/bin/clang
              export BLOOD_LD=${pkgs.lld}/bin/lld
              export PATH=${pkgs.clang}/bin:${pkgs.lld}/bin:$PATH
              "$blood_bin" build --std-store "$work/std-store"
            )

            rm -rf ./std-store
            mv "$work/std-store" ./std-store
            rm -rf "$work"

            runHook postBuild
          '' else ":";

          installPhase = ''
            runHook preInstall

            mkdir -p $out/libexec/blood $out/bin
            cp -R . $out/libexec/blood
            chmod +x $out/libexec/blood/blood
            makeWrapper $out/libexec/blood/blood $out/bin/blood

            if [ -x $out/libexec/blood/blood-dev ]; then
              makeWrapper $out/libexec/blood/blood-dev $out/bin/blood-dev
            fi

            runHook postInstall
          '';

          meta = {
            description = "Blood compiler toolchain";
            homepage = "https://blood-lang.org";
            license = lib.licenses.mit;
            sourceProvenance = [ lib.sourceTypes.binaryNativeCode ];
            platforms = systems;
          };
        };

      eachSystem =
        f: nixpkgs.lib.genAttrs systems (system: f system nixpkgs.legacyPackages.${system});

      bloodEnv =
        pkgs:
        pkgs.lib.optionalAttrs pkgs.stdenv.hostPlatform.isLinux {
          BLOOD_CC = "${pkgs.clang}/bin/clang";
          BLOOD_LD = "${pkgs.lld}/bin/lld";
        };

      mkPkgCache = pkgs:
        pkgs.runCommand "blood-pkg-cache-${version}" {
          nativeBuildInputs = [ pkgs.python3 ];
        } ''
          python3 ${./tools/gen_pkg_cache.py} ${bloodSourceFor pkgs} ${./package.lock} "$out/v1/pkgs"
        '';

      mkBldiff =
        system: pkgs:
        let
          isLinux = pkgs.stdenv.hostPlatform.isLinux;
          pkgCache = mkPkgCache pkgs;
        in
        pkgs.stdenv.mkDerivation {
          pname = "bldiff";
          version = bldiffVersion;
          src = ./.;

          nativeBuildInputs = [
            (mkBlood system pkgs)
            pkgs.gnumake
            pkgs.git
          ]
          ++ pkgs.lib.optionals isLinux [
            pkgs.clang
            pkgs.lld
          ];

          env = (bloodEnv pkgs) // {
            BLOOD_TOOLCHAIN = "local";
            BLOOD_OFFLINE = "1";
          };

          preBuild = ''
            cp -R ${pkgCache} "$TMPDIR/blood-pkg-cache"
            chmod -R u+w "$TMPDIR/blood-pkg-cache"
            export BLOOD_PKG_CACHE="$TMPDIR/blood-pkg-cache/v1/pkgs"
          '';

          buildPhase = ''
            runHook preBuild
            make build
            runHook postBuild
          '';

          installPhase = ''
            runHook preInstall
            install -Dm755 bldiff $out/bin/bldiff
            runHook postInstall
          '';

          dontStrip = true;

          meta = {
            description = "bldiff — Blood Line Diff";
            homepage = "https://github.com/tbreslein/bldiff";
            license = pkgs.lib.licenses.mit;
            mainProgram = "bldiff";
            platforms = systems;
          };
        };

      mkBldiffChecks =
        system: pkgs:
        let
          isLinux = pkgs.stdenv.hostPlatform.isLinux;
          pkgCache = mkPkgCache pkgs;
        in
        pkgs.stdenv.mkDerivation {
          pname = "bldiff-checks";
          version = bldiffVersion;
          src = ./.;

          nativeBuildInputs = [
            (mkBlood system pkgs)
            pkgs.gnumake
            pkgs.python3
            pkgs.tmux
            pkgs.git
          ]
          ++ pkgs.lib.optionals isLinux [
            pkgs.clang
            pkgs.lld
          ];

          env = (bloodEnv pkgs) // {
            BLOOD_TOOLCHAIN = "local";
            BLOOD_OFFLINE = "1";
          };

          preBuild = ''
            cp -R ${pkgCache} "$TMPDIR/blood-pkg-cache"
            chmod -R u+w "$TMPDIR/blood-pkg-cache"
            export BLOOD_PKG_CACHE="$TMPDIR/blood-pkg-cache/v1/pkgs"
          '';

          buildPhase = ''
            runHook preBuild
            make check test
            runHook postBuild
          '';

          doCheck = true;
          checkPhase = ''
            runHook preCheck
            make smoke bench
            runHook postCheck
          '';

          installPhase = "touch $out";
        };
    in
    {
      packages = eachSystem (
        system: pkgs:
        let
          blood = mkBlood system pkgs;
          bldiff = mkBldiff system pkgs;
        in
        {
          inherit blood bldiff;
          default = bldiff;
        }
      );

      checks = eachSystem (
        system: pkgs:
        let
          tests = mkBldiffChecks system pkgs;
        in
        {
          bldiff = mkBldiff system pkgs;
          inherit tests;
          default = tests;
        }
      );

      devShells = eachSystem (
        system: pkgs:
        {
          default = pkgs.mkShell {
            packages = [
              (mkBlood system pkgs)
              pkgs.git
              pkgs.curl
              pkgs.cacert
              pkgs.python3
              pkgs.tmux
              pkgs.gnumake
            ]
            ++ pkgs.lib.optionals pkgs.stdenv.hostPlatform.isLinux [
              pkgs.clang
              pkgs.lld
            ];

            env = {
              SSL_CERT_FILE = "${pkgs.cacert}/etc/ssl/certs/ca-bundle.crt";
              BLOOD_TOOLCHAIN = "local";
            } // bloodEnv pkgs;

            shellHook = ''
              echo "bldiff dev shell — $(blood --version | head -n 1)"
            '';
          };
        }
      );
    };
}
