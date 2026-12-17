export const companionDefinitions = [
  { id: "qubi", weight: 1, size: 194, reveal: 0.77, offset: 48 },
  { id: "pola", weight: 1, size: 204, reveal: 0.76, offset: 33 },
  { id: "spin", weight: 1, size: 214, reveal: 0.74, offset: 55 },
  { id: "enti", weight: 1, size: 207, reveal: 0.755, offset: 43 },
] as const;

export type CompanionId = (typeof companionDefinitions)[number]["id"];

type Selection = {
  preferred?: CompanionId;
  weights?: Partial<Record<CompanionId, number>>;
  random?: () => number;
};

/** Session-local selection. A preferred ID and weights are available to future integrations. */
export function selectCompanion({
  preferred,
  weights,
  random = Math.random,
}: Selection = {}): CompanionId {
  if (preferred) return preferred;
  const options = companionDefinitions.map(({ id, weight }) => {
    const custom = weights?.[id];
    return {
      id,
      weight:
        custom !== undefined && Number.isFinite(custom)
          ? Math.max(0, custom)
          : weight,
    };
  });
  const maxWeight = Math.max(...options.map(({ weight }) => weight));
  if (!maxWeight) return companionDefinitions[0].id;
  const total = options.reduce(
    (sum, option) => sum + option.weight / maxWeight,
    0,
  );
  let ticket = random() * total;
  for (const option of options) {
    ticket -= option.weight / maxWeight;
    if (ticket < 0) return option.id;
  }
  return (
    options.filter(({ weight }) => weight > 0).at(-1)?.id ??
    companionDefinitions[0].id
  );
}
