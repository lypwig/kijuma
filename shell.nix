{ pkgs ? import <nixpkgs> {} }:

pkgs.mkShell {
  packages = with pkgs; [ libGL libx11 expat zlib wl-clipboard ];

  LD_LIBRARY_PATH = pkgs.lib.makeLibraryPath [
    pkgs.libGL pkgs.libx11 pkgs.stdenv.cc.cc.lib pkgs.expat pkgs.zlib
  ];
}
