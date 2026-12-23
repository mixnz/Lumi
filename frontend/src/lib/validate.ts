/** Reads a whole number typed in a field; throws an Error with a Vietnamese reason when it is not valid. */
export function wholeNumber(text: string, label: string, min: number, max: number): number {
  const trimmed = text.trim();
  const value = Number(trimmed);
  if (trimmed === "" || !Number.isInteger(value) || value < min || value > max) {
    throw new Error(`${label} phải là số nguyên từ ${min} đến ${max}.`);
  }
  return value;
}
