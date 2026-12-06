# Shipping Crate Designer — sample parts

Three sample parts for the builder interview.

## Included

- `PART-001-machined-steel-bracket.glb` — compact 360 mm wide bracket with stiffeners and bosses.
- `PART-002-long-steel-shaft.glb` — long, stepped shaft, ~1.55 m length.
- `PART-003-irregular-aluminum-housing.glb` — open-top asymmetric housing with walls, flanges and bosses.
- `parts.json` — part IDs, names, material densities, assumed shipping masses and measured geometric extents.

## Usage

GLB uses meters in a right-handed coordinate system with Z up in these source models. Three.js GLTFLoader loads `.glb` files directly; Three.js may reorient loaded assets internally depending on scene conventions. Compute bounds from loaded geometry and confirm that model-scale conversions are correct.
