# R14F native BFRES geometry

Input CI: https://github.com/969981/ACNH_Resources/actions/runs/46332627529 ; artifact 15338473262, SHA256 c66d758a5b9f05ee8f410273295ec4fd23ff782b04885d9c6bbdd7ec8e5362da.

Local independent bounded BFRES v9 decoder: 15/15 models, 17 shapes, 17,798 vertex records, 22,847 triangles. All individual GLBs reloaded with triangle counts matching; maximum raw source bounding box absolute error 6.332993507385254e-7. No third-party binary converter used. Local evidence package SHA256 4357eacf4bfbca3eb3b5b4361fa4ef3ecf714fde5f7fadad63fefea31eb7135b; geometry report SHA256 b81f7ea6848feba46a860ecc1df975a649fba1224113c9940b90a778c81e8fe6. Local artifact is not published in GitHub; CI verified the input bytes, not the new decoder.

Ant00 furniture-only candidate: 8 native furniture meshes, 10,657 triangles, 2 non-rendered markers. GLB SHA256 c8d3f0e4c57660f1cc587921e83b9f388fc3cfe25b14f83ee035cb8e5c6721fe. Neutral materials, no original textures, walls, floor or verified scene transform. Two skinned pilot models exported raw positions, not rest pose.

Raw FVTX _p0 format 0x1805 float32x3, stride 12; FSHP triangle list topology 3, uint16 index format 1. GPU sections bounded against _RLT. Source geometry and index bytes hashed, native bounding box compared. No runtime placement heights verified. Next: native UV/normal/texture binding, rigid bone rest transforms, original room materials and placement semantics. Do not merge to default or integrate into store yet.
