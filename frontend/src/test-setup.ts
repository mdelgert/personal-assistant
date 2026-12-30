// jsdom has no layout, so it lacks this browser API that assistant-ui needs.
globalThis.ResizeObserver = class {
  observe() {}
  unobserve() {}
  disconnect() {}
};
