import type {
  ResearchAreaRecord,
  ResearchHighlightRecord,
} from "../schema/research";

/** Proposed topic labels are visible in the local preview only until reviewed. */
export const researchAreas: readonly ResearchAreaRecord[] = [
  {
    id: "microwave-quantum-engineering",
    state: "pending",
    displayOrder: 1,
    visible: true,
    content: {
      "zh-TW": {
        title: "微波量子工程",
        summary: "建議主題範例，等待實驗室確認。",
        interests: [],
      },
      en: {
        title: "Microwave Quantum Engineering",
        summary: "Suggested topic example · awaiting laboratory confirmation.",
        interests: [],
      },
    },
  },
  {
    id: "magnonics",
    state: "pending",
    displayOrder: 2,
    visible: true,
    content: {
      "zh-TW": {
        title: "磁振子學",
        summary: "建議主題範例，等待實驗室確認。",
        interests: [],
      },
      en: {
        title: "Magnonics",
        summary: "Suggested topic example · awaiting laboratory confirmation.",
        interests: [],
      },
    },
  },
  {
    id: "waveguide-qed",
    state: "pending",
    displayOrder: 3,
    visible: true,
    content: {
      "zh-TW": {
        title: "波導量子電動力學",
        summary: "建議主題範例，等待實驗室確認。",
        interests: [],
      },
      en: {
        title: "Waveguide QED",
        summary: "Suggested topic example · awaiting laboratory confirmation.",
        interests: [],
      },
    },
  },
  {
    id: "non-hermitian-physics",
    state: "pending",
    displayOrder: 4,
    visible: true,
    content: {
      "zh-TW": {
        title: "非厄米物理",
        summary: "建議主題範例，等待實驗室確認。",
        interests: [],
      },
      en: {
        title: "Non-Hermitian Physics",
        summary: "Suggested topic example · awaiting laboratory confirmation.",
        interests: [],
      },
    },
  },
];

export const researchHighlights: readonly ResearchHighlightRecord[] = [];
