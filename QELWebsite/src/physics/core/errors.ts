export class PhysicsInputError extends RangeError {
  constructor(message: string) {
    super(message);
    this.name = "PhysicsInputError";
  }
}

export class PhysicsNumericalError extends RangeError {
  constructor(message: string) {
    super(message);
    this.name = "PhysicsNumericalError";
  }
}

export function finite(value: number, name: string): number {
  if (!Number.isFinite(value))
    throw new PhysicsInputError(`${name} must be finite`);
  return value;
}

export function representable(value: number, name: string): number {
  if (!Number.isFinite(value))
    throw new PhysicsNumericalError(`${name} exceeds Float64 range`);
  return value;
}
