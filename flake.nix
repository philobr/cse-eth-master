{
  description = "cse-master — a planner for the ETH Zürich MSc CSE.";

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixos-26.05";
  };

  outputs =
    { self, nixpkgs }:
    let
      # Linux and macOS (Apple Silicon and Intel).
      systems = [
        "x86_64-linux"
        "aarch64-linux"
        "aarch64-darwin"
        "x86_64-darwin"
      ];
      forAllSystems =
        f:
        nixpkgs.lib.genAttrs systems (
          system:
          f {
            pkgs = nixpkgs.legacyPackages.${system};
            inherit system;
          }
        );
      pythonFor = pkgs: pkgs.python3.withPackages (ps: [ ps.jinja2 ]);
    in
    {
      packages = forAllSystems (
        { pkgs, system }:
        {
          default = self.packages.${system}.dashboard;

          dashboard = pkgs.stdenv.mkDerivation {
            name = "cse-master-dashboard";
            src = self;
            nativeBuildInputs = [ (pythonFor pkgs) ];

            dontConfigure = true;

            buildPhase = ''
              runHook preBuild
              python3 src/main.py
              runHook postBuild
            '';

            installPhase = ''
              runHook preInstall
              cp -r build $out
              runHook postInstall
            '';
          };
        }
      );

      devShells = forAllSystems (
        { pkgs, ... }:
        {
          default = pkgs.mkShell {
            packages = [
              (pythonFor pkgs)
              pkgs.gnumake
            ];
          };
        }
      );

      # `nix fmt`, taken from the pinned nixpkgs so formatting is a property of
      # this repo rather than of whoever is editing it.
      formatter = forAllSystems ({ pkgs, ... }: pkgs.nixfmt-tree);
    };
}
