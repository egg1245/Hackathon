export function element<T extends HTMLElement = HTMLElement>(id: string): T {
  const found = document.getElementById(id);
  if (!found) throw new Error(`Missing UI element: ${id}`);
  return found as T;
}
export const text = (id: string, value: string): void => { element(id).textContent = value; };
export function option(value: string, label: string): HTMLOptionElement {
  const item = document.createElement('option'); item.value = value; item.textContent = label; return item;
}
export function cell(value: string): HTMLTableCellElement {
  const item = document.createElement('td'); item.textContent = value; return item;
}
