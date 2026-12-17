export type ScientificWarning = Readonly<{
  code: string;
  severity: "model" | "numerical" | "information";
  message: string;
}>;

export type ModelIdentity = Readonly<{
  modelId: string;
  modelRevision: string;
  configRevision: number;
}>;

export type PhysicsResultBase = ModelIdentity &
  Readonly<{
    validationStatus: "valid";
    validationWarnings: readonly ScientificWarning[];
  }>;

export function deepFreeze<T>(value: T): Readonly<T> {
  if (value !== null && typeof value === "object" && !Object.isFrozen(value)) {
    Object.freeze(value);
    for (const child of Object.values(value)) deepFreeze(child);
  }
  return value;
}

export const matchesRevision = (
  result: ModelIdentity,
  expected: ModelIdentity,
) =>
  result.modelId === expected.modelId &&
  result.modelRevision === expected.modelRevision &&
  result.configRevision === expected.configRevision;
