# R14G native vertex attributes and partial albedo

Local replay of 15 SHA-pinned R14E2 BFRES sources (CI 46332627529). 17 FVTX groups, 73 attributes: 17 positions, 17 normals, 17 tangents, 17 UV0, 3 UV1, 2 rigid index streams. All 15 GLBs reloaded with matching triangles. Normal lengths 0.9985168286–1.0014102288. FMAT v9 texture-name array at +0x30, count byte +0x9D; 17 materials, 58 texture name references, 23 embedded matches, 35 unresolved. 561 external dictionary keys from R14E2 all textures.bntx. Six embedded BNTX containers, 23 BRTI entries, four BC1 albedo PNGs independently deswizzled and decoded. Ant00 candidate uses three albedos, remaining material neutral. No shader parity, UV orientation, variant selection, skin rest, or scene transforms verified. No native support height verified.

Local evidence ZIP SHA256 85991853cbdf6212159a49ee27f29abec3aa4ff9a946ee8fa7ce15f36bbd0aa1; GLB af39c1cb1198b025a94e57afec45cc969d6239db7c2744f34d35d0ae8afcaa54; report 50e02692a657eba89363d193c655b378051e1fd89d969a4eae5ed7d2ffe0866f. These local artifacts are not yet committed or independently replayed in CI. Next: exact variant inventory including ReFabric names and missing mReBody_Alb. Do not merge default or integrate store.

Final ZIP verified all 31 listed hashes after excluding interpreter cache. R14G2 variant-input workflow added separately.
