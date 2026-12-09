import { useEffect, useState } from 'react';
import { fetchQuery, useQuery } from './api';
import { useStore } from './store';
import type { Card, LibraryPage } from './types';

const PATH = '/api/library';
const MAX_PAGES = 40;

/** Whether there is a library to show: a signed-in account, or the demo one. */
export function useHasLibrary(): boolean {
  return useStore((state) => !!state.session && (state.session.signed_in || state.session.demo));
}

/**
 * Everything saved in the library. The first page is the one the rail already has; the
 * rest arrive page by page behind it, so a big library fills in without holding the view.
 */
export function useWholeLibrary(enabled: boolean) {
  const first = useQuery<LibraryPage>(enabled ? PATH : null, 120_000);
  const [rest, setRest] = useState<Card[]>([]);
  const [filling, setFilling] = useState(false);
  const page = first.data;

  useEffect(() => {
    setRest([]);
    if (!page?.next) {
      setFilling(false);
      return;
    }
    let alive = true;
    setFilling(true);
    void (async () => {
      const more: Card[] = [];
      let next: number | null | undefined = page.next;
      for (let turn = 0; alive && next != null && turn < MAX_PAGES; turn += 1) {
        const answer: LibraryPage = await fetchQuery<LibraryPage>(`${PATH}?offset=${next}`, 120_000);
        more.push(...answer.items);
        next = answer.next;
        if (alive) setRest([...more]);
      }
    })()
      .catch(() => undefined)
      .finally(() => alive && setFilling(false));
    return () => {
      alive = false;
    };
  }, [page]);

  return {
    items: page ? [...page.items, ...rest] : [],
    loading: first.loading,
    filling,
    error: first.error,
    reload: first.reload,
  };
}
