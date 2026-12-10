export function planBillingPeriod(durationDays: number) {
  if (durationDays <= 31) return "mês";

  const months = Math.max(1, Math.round((durationDays * 12) / 365));
  if (months % 12 === 0) {
    const years = months / 12;
    return `${years} ${years === 1 ? "ano" : "anos"}`;
  }

  return `${months} ${months === 1 ? "mês" : "meses"}`;
}
