import { useEffect, useMemo, useState } from 'react';
import { Disc3, ListMusic, Search, UserRound, X, type LucideIcon } from 'lucide-react';
import { matches, plural } from '../lib/format';
import { useTitle } from '../lib/hooks';
import { usePageReady } from '../lib/perf';
import { useHasLibrary, useWholeLibrary } from '../lib/library';
import { navigate } from '../lib/router';
import { Cards } from '../components/Cards';
import { Chips, LoadError, Notice, SkeletonCards } from '../components/ui';

export type Shelf = 'albums' | 'artists' | 'playlists';
type Sort = 'recent' | 'name' | 'by';

const shelves: Record<
  Shelf,
  { type: string; title: string; one: string; many: string; none: string; by?: string; icon: LucideIcon; empty: string }
> = {
  albums: {
    type: 'album',
    title: 'Álbuns',
    one: 'álbum salvo',
    many: 'álbuns salvos',
    none: 'Nenhum álbum salvo',
    by: 'Artista',
    icon: Disc3,
    empty: 'Abra um álbum e use o botão de salvar ao lado de Tocar. Ele passa a aparecer aqui.',
  },
  artists: {
    type: 'artist',
    title: 'Artistas',
    one: 'artista seguido',
    many: 'artistas seguidos',
    none: 'Nenhum artista seguido',
    icon: UserRound,
    empty: 'Abra a página de um artista e escolha Seguir. Ele passa a aparecer aqui.',
  },
  playlists: {
    type: 'playlist',
    title: 'Playlists',
    one: 'playlist',
    many: 'playlists',
    none: 'Nenhuma playlist ainda',
    by: 'Criador',
    icon: ListMusic,
    empty: 'As playlists que você criar ou salvar no Spotify aparecem aqui.',
  },
};

/** One kind of saved thing, as a grid: the library the rail no longer has to carry. */
export function LibraryView({ shelf }: { shelf: Shelf }) {
  const about = shelves[shelf];
  const hasLibrary = useHasLibrary();
  const library = useWholeLibrary(hasLibrary);
  const [filter, setFilter] = useState('');
  const [sort, setSort] = useState<Sort>('recent');
  useTitle(about.title);
  usePageReady(!hasLibrary || !library.loading, shelf);

  useEffect(() => {
    setFilter('');
    setSort('recent');
  }, [shelf]);

  const all = useMemo(() => library.items.filter((item) => item.type === about.type), [library.items, about.type]);
  const shown = useMemo(() => {
    const rows = filter ? all.filter((item) => matches(`${item.name} ${item.subtitle ?? ''}`, filter)) : all;
    if (sort === 'recent') return rows;
    const text = (value: string | undefined) => value ?? '';
    return [...rows].sort((a, b) =>
      sort === 'name'
        ? a.name.localeCompare(b.name, 'pt-BR')
        : text(a.subtitle).localeCompare(text(b.subtitle), 'pt-BR') || a.name.localeCompare(b.name, 'pt-BR'),
    );
  }, [all, filter, sort]);

  const sorts: { id: Sort; name: string }[] = [
    { id: 'recent', name: 'Recentes' },
    { id: 'name', name: 'Nome' },
    ...(about.by ? [{ id: 'by' as const, name: about.by }] : []),
  ];

  return (
    <div className="page">
      <h1 className="page-title-plain">{about.title}</h1>
      {!hasLibrary ? (
        <Notice
          icon={about.icon}
          title="Sua biblioteca aparece aqui"
          action={
            <button type="button" className="btn btn-primary" onClick={() => navigate('#/settings')}>
              Entrar com Spotify
            </button>
          }
        >
          Entre com sua conta para ver o que você salvou no Spotify.
        </Notice>
      ) : library.loading ? (
        <SkeletonCards count={12} />
      ) : library.error ? (
        <LoadError message={library.error.message} retry={library.reload} />
      ) : all.length === 0 && !library.filling ? (
        <Notice icon={about.icon} title={about.none}>
          {about.empty}
        </Notice>
      ) : (
        <>
          <p className="page-facts" aria-live="polite">
            {plural(all.length, about.one, about.many)}
            {library.filling ? ' até agora, carregando o resto' : ''}
          </p>
          <div className="list-tools">
            <label className="field field-small page-filter">
              <Search size={15} aria-hidden="true" />
              <input
                type="search"
                value={filter}
                onChange={(event) => setFilter(event.target.value)}
                placeholder={`Filtrar ${about.title.toLowerCase()}`}
                aria-label={`Filtrar ${about.title.toLowerCase()}`}
                spellCheck={false}
              />
              {filter && (
                <button type="button" className="field-clear" aria-label="Limpar filtro" onClick={() => setFilter('')}>
                  <X size={14} aria-hidden="true" />
                </button>
              )}
            </label>
            <Chips options={sorts} value={sort} onChange={setSort} label="Ordem" />
          </div>
          {shown.length === 0 ? (
            <Notice icon={Search} title="Nada com esse filtro">
              Nenhum item de {about.title.toLowerCase()} tem “{filter}” no nome. Apague o filtro para ver tudo.
            </Notice>
          ) : (
            <Cards items={shown} label={about.title} />
          )}
        </>
      )}
    </div>
  );
}
