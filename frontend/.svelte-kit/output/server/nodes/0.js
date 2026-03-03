

export const index = 0;
let component_cache;
export const component = async () => component_cache ??= (await import('../entries/pages/_layout.svelte.js')).default;
export const imports = ["_app/immutable/nodes/0.CRZPCO15.js","_app/immutable/chunks/HeB_6Xbg.js"];
export const stylesheets = ["_app/immutable/assets/0.JxJ4vTQj.css"];
export const fonts = [];
