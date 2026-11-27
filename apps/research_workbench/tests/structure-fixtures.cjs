"use strict";
// Deterministic renderer fixtures. These are visual inputs, not calculation
// results or scientific qualification evidence.
module.exports = {
  molecule: { symbols: ["O", "H", "H"], positions: [[0, 0, 0], [0.7586, 0, 0.5043], [-0.7586, 0, 0.5043]], cell: [[0, 0, 0], [0, 0, 0], [0, 0, 0]], pbc: [false, false, false] },
  triclinic: { symbols: ["Ti", "O", "O", "Ti", "O", "O"], positions: [[0, 0, 0], [1.3, 0.8, 1.2], [0.4, 2, 1.4], [2, 1.2, 2.1], [2.9, 2.4, 1.1], [1.2, 1.4, 3]], cell: [[4.1, 0, 0], [1.2, 3.7, 0], [0.6, 0.9, 4.3]], pbc: [true, true, true] },
  surface: { symbols: Array.from({ length: 48 }, (_, i) => i % 3 ? "O" : "Ti"), positions: Array.from({ length: 48 }, (_, i) => [i % 4 * 1.9 + (Math.floor(i / 16) % 2 ? 0.3 : 0), Math.floor(i / 4) % 4 * 1.9, Math.floor(i / 16) * 1.6]), cell: [[7.6, 0, 0], [0, 7.6, 0], [0.8, 0.4, 20]], pbc: [true, true, false] }
};
