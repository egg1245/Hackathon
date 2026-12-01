export const number = (value: number): string => value.toLocaleString('en-GB', { maximumFractionDigits: 0 });
export const percent = (served: number, unmet: number): string => served + unmet ? `${(100 * served / (served + unmet)).toFixed(1)}%` : '—';
export function time(minutes: number): string {
  return `${String(Math.floor(minutes / 60)).padStart(2, '0')}:${String(minutes % 60).padStart(2, '0')}`;
}
export const endTime = (tick: number): string => time((tick + 1) * 15);
export const zoneName = (zone: string): string => zone.replaceAll('_', ' ');
