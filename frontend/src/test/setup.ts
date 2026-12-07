import "@testing-library/jest-dom/vitest";

// jsdom'da yo'q brauzer API'lari
URL.createObjectURL ??= () => "blob:test";
URL.revokeObjectURL ??= () => {};
Element.prototype.scrollIntoView ??= function scrollIntoView() {};
