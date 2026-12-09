// The 3D view's colours: navy paper, pale packing, amber parts, yellow for what is picked, green guides.
export const PAPER = 0x0f3b73, FLOOR = 0x0b2c57, LINE = 0xf1f6fc, FADE = 0x9fc6ea, AMBER = 0xf2b866, YELLOW = 0xffd400;
// In a box of layers each layer's parts have their own color, from the floor up; a box of one layer keeps them amber.
const LAYERS = [AMBER, 0xf28b82, 0xb9a3f2, 0x6fd3e0, 0xf29bc9, 0x8fa2f7, 0xffc59e]; // no green: the guides are green
export const layerColor = (k: number) => LAYERS[k % LAYERS.length]; // k: 0 on the floor
export const GUIDE = 0x7cffb0; // the "View layers" guide lines and separators
