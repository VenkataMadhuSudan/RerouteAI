/**
 * Exact major-to-minor unit currency helpers avoiding floating-point arithmetic drift.
 */

export function majorToMinorUnits(majorInput: string | number): number {
  const str = String(majorInput).trim().replace(/,/g, "");
  if (!str || !/^\d+(\.\d{1,2})?$/.test(str)) {
    throw new Error("Enter a valid non-negative amount with up to 2 decimal places.");
  }
  const [whole, frac = ""] = str.split(".");
  const paddedFrac = (frac + "00").slice(0, 2);
  return parseInt(whole, 10) * 100 + parseInt(paddedFrac, 10);
}

export function formatMinorCurrency(minorUnits: number, currency: string = "INR"): string {
  const major = minorUnits / 100;
  try {
    return new Intl.NumberFormat("en-IN", {
      style: "currency",
      currency,
      maximumFractionDigits: minorUnits % 100 === 0 ? 0 : 2,
    }).format(major);
  } catch {
    return `${currency} ${major.toFixed(2)}`;
  }
}

export function formatMinutesToTime(minFromMidnight: number): string {
  const clamped = Math.max(0, Math.min(1439, minFromMidnight));
  const h = Math.floor(clamped / 60);
  const m = clamped % 60;
  const period = h >= 12 ? "PM" : "AM";
  const h12 = h % 12 === 0 ? 12 : h % 12;
  return `${h12}:${String(m).padStart(2, "0")} ${period}`;
}
