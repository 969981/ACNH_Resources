# ADB-141C converter fix
CI 46330699031 failed downloading retired nightly-20261028 (HTTP 404); decoder not run. GitHub release API verified nightly-20261127 contains the Linux archive and SHA256SUMS. Pin both published asset SHA256 digests plus check archive against upstream checksum file. No pixel result until new CI passes. Other workflows unchanged.
