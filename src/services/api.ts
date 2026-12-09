import { invoke, isTauri } from '@tauri-apps/api/core';
export type Row = Record<string, any>;
let token = sessionStorage.getItem('pos-session') || '';
export function setToken(value: string) { token = value; value ? sessionStorage.setItem('pos-session', value) : sessionStorage.removeItem('pos-session'); }
export async function api<T = any>(command: string, args: Row = {}): Promise<T> {
  if (isTauri()) { try { return await invoke<T>('command', { command, args, token }); } catch (e) { throw new Error(String(e)); } }
  const response = await fetch('/api/command', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ command, args, token }) });
  const result = await response.json();
  if (!result.ok) throw new Error(result.error || 'The operation could not be completed');
  return result.data;
}
export async function chooseFile(save: boolean, extension = 'db') { if (!isTauri()) return null; const dialog = await import('@tauri-apps/plugin-dialog'); const options = { filters: [{ name: 'POS database', extensions: [extension] }] }; return save ? dialog.save(options) : dialog.open({ ...options, multiple: false, directory: false }); }
export const desktop = isTauri;
