import { useCallback } from 'react';
import { useStore } from '../context/StoreContext';
import { hasPermission } from '../utils/format';

export function usePermission() {
  const { data } = useStore();
  const user = data?.user;
  const can = useCallback((permission: string) => hasPermission(user, permission), [user]);
  return { user, can };
}
