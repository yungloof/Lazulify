import { memo, useLayoutEffect, useMemo, useRef, useState, type RefObject } from 'react';
import { useVirtualizer } from '@tanstack/react-virtual';
import { FileMusic, FolderOpen, FolderX, ListFilter, Pause, Play, X } from 'lucide-react';
import { playTrack, toggle } from '../lib/actions';
import { ApiError, get, invalidate, post, useQuery } from '../lib/api';
import { bytes, matches, plural, span } from '../lib/format';
import { useTitle } from '../lib/hooks';
import { usePageReady } from '../lib/perf';
import { useSettings } from '../lib/settings';
import { useStore } from '../lib/store';
import type { LocalLibrary, Track } from '../lib/types';
import { TrackTable } from '../components/TrackTable';
import { Cover, LoadError, Notice, SkeletonRows } from '../components/ui';

const PATH = '/api/local';
const VIRTUAL_FROM = 20;
const LOOSE = 'local:loose';
const either = new Intl.ListFormat('pt-BR', { type: 'disjunction' });

type Group = {
  uri: string;
  id: string;
  title: string;
  artist: string;
  year: number | null;
  image: string | null;
  tracks: Track[];
  duration: number;
  formats: string[];
  loose: boolean;
};

/** Albums in the order the library lists them; files with no album tag gather at the end. */
function group(tracks: Track[]): Group[] {
  const found = new Map<string, Group>();
  for (const track of tracks) {
    const uri = track.album?.uri ?? LOOSE;
    let entry = found.get(uri);
    if (!entry) {
      entry = {
        uri,
        id: uri.replaceAll(':', '-'),
        title: track.album?.name ?? 'Faixas soltas',
        artist: track.album?.artist ?? '',
        year: track.album?.year ?? null,
        image: null,
        tracks: [],
        duration: 0,
        formats: [],
        loose: !track.album,
      };
      found.set(uri, entry);
    }
    entry.tracks.push(track);
    entry.duration += track.duration_ms;
    entry.image ??= track.image;
    const format = track.source?.kind === 'local' ? track.source.format : '';
    if (format && !entry.formats.includes(format)) entry.formats.push(format);
  }
  const all = [...found.values()];
  return [...all.filter((entry) => !entry.loose), ...all.filter((entry) => entry.loose)];
}

function PlayGroup({ entry }: { entry: Group }) {
  const active = useStore((state) => state.player.context_uri === entry.uri);
  const playing = useStore((state) => state.player.is_playing) && active;
  const Icon = playing ? Pause : Play;
  return (
    <button
      type="button"
      className="play-disc"
      aria-label={playing ? `Pausar ${entry.title}` : `Tocar ${entry.title}`}
      onClick={() => (active ? toggle() : playTrack(entry.tracks[0], entry.uri, entry.tracks))}
    >
      <Icon size={20} fill="currentColor" aria-hidden="true" />
    </button>
  );
}

const AlbumSection = memo(function AlbumSection({
  entry,
  scroller,
}: {
  entry: Group;
  scroller?: RefObject<HTMLElement | null>;
}) {
  const facts = [
    entry.artist,
    entry.year,
    `${plural(entry.tracks.length, 'faixa', 'faixas')}, ${span(entry.duration)}`,
    entry.formats.join(', '),
  ].filter(Boolean);
  return (
    <section className="local-album" aria-labelledby={entry.id}>
      <header className="local-album-head">
        <Cover src={entry.image} className="local-album-art" />
        <div className="local-album-text">
          <h2 id={entry.id} className="local-album-title">
            {entry.title}
          </h2>
          <p className="local-album-meta">{facts.join(' · ')}</p>
        </div>
        <PlayGroup entry={entry} />
      </header>
      <TrackTable
        tracks={entry.tracks}
        context={entry.uri}
        variant={entry.loose ? 'list' : 'album'}
        header={false}
        mainArtist={entry.artist || null}
        scroller={scroller}
        label={`Faixas de ${entry.title}`}
      />
    </section>
  );
});

/** Every album, drawing only the ones near the viewport once there are many. */
function Albums({ groups, scroller }: { groups: Group[]; scroller: RefObject<HTMLElement | null> }) {
  const compact = useSettings((state) => state.density === 'compacta');
  const body = useRef<HTMLDivElement>(null);
  const virtual = groups.length > VIRTUAL_FROM;
  const [margin, setMargin] = useState(0);

  useLayoutEffect(() => {
    if (!virtual || !body.current || !scroller.current) return;
    const measure = () => {
      if (!body.current || !scroller.current) return;
      const box = scroller.current;
      const next = Math.round(body.current.getBoundingClientRect().top - box.getBoundingClientRect().top + box.scrollTop);
      setMargin((before) => (before === next ? before : next));
    };
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(scroller.current);
    if (body.current.parentElement) observer.observe(body.current.parentElement);
    return () => observer.disconnect();
  }, [virtual, scroller]);

  const virtualizer = useVirtualizer({
    count: virtual ? groups.length : 0,
    getScrollElement: () => scroller.current,
    estimateSize: (index) => 140 + groups[index].tracks.length * (compact ? 42 : 50),
    getItemKey: (index) => groups[index].uri,
    overscan: 2,
    scrollMargin: margin,
  });

  if (!virtual) {
    return (
      <div className="local-albums">
        {groups.map((entry) => (
          <AlbumSection key={entry.uri} entry={entry} scroller={scroller} />
        ))}
      </div>
    );
  }
  return (
    <div ref={body} className="local-albums" style={{ height: virtualizer.getTotalSize(), position: 'relative' }}>
      {virtualizer.getVirtualItems().map((item) => (
        <div
          key={item.key}
          ref={virtualizer.measureElement}
          data-index={item.index}
          className="local-slot"
          style={{ transform: `translateY(${item.start - virtualizer.options.scrollMargin}px)` }}
        >
          <AlbumSection entry={groups[item.index]} />
        </div>
      ))}
    </div>
  );
}

/** Point the library at another folder. Opens in place, under the folder line. */
function FolderForm({ library, close }: { library: LocalLibrary; close: () => void }) {
  const [path, setPath] = useState(library.folder);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState('');

  const send = async (value: string | null) => {
    setBusy(true);
    setProblem('');
    try {
      await post(`${PATH}/folder`, { path: value });
      invalidate(PATH);
      close();
    } catch (error) {
      setProblem(error instanceof ApiError ? error.message : 'Não deu para trocar a pasta.');
      setBusy(false);
    }
  };

  return (
    <form
      className="set-form local-form"
      onSubmit={(event) => {
        event.preventDefault();
        void send(path);
      }}
    >
      <label className="set-field">
        <span>Caminho da pasta</span>
        <input
          type="text"
          value={path}
          onChange={(event) => setPath(event.target.value)}
          placeholder="C:\Users\você\Music"
          autoComplete="off"
          spellCheck={false}
          autoFocus
          aria-invalid={!!problem}
          aria-describedby={problem ? 'local-folder-problem' : 'local-folder-hint'}
        />
      </label>
      <button type="submit" className="btn btn-primary" disabled={busy || !path.trim()}>
        {busy ? 'Lendo a pasta' : 'Usar esta pasta'}
      </button>
      {!library.default && (
        <button type="button" className="btn" onClick={() => void send(null)} disabled={busy}>
          Voltar para a pasta padrão
        </button>
      )}
      <button type="button" className="btn btn-quiet" onClick={close}>
        Cancelar
      </button>
      {problem ? (
        <p className="set-problem" id="local-folder-problem" role="alert">
          {problem}
        </p>
      ) : (
        <p className="local-hint" id="local-folder-hint">
          No Explorador de Arquivos, clique na barra de endereço da pasta e copie o caminho. Subpastas entram junto.
        </p>
      )}
    </form>
  );
}

export function LocalView({ scroller }: { scroller: RefObject<HTMLElement | null> }) {
  useTitle('Arquivos locais');
  usePageReady(true);
  const query = useQuery<LocalLibrary>(PATH, 30_000);
  const library = query.data;
  const [filter, setFilter] = useState('');
  const [choosing, setChoosing] = useState(false);
  const [reading, setReading] = useState(false);
  const toast = useStore((state) => state.toast);
  const native = useStore((state) => state.session?.desktop.available === true);
  const [picking, setPicking] = useState<'idle' | 'choosing' | 'reading'>('idle');

  const shown = useMemo(() => {
    const tracks = library?.tracks ?? [];
    const wanted = filter.trim();
    if (!wanted) return tracks;
    return tracks.filter((track) =>
      matches(`${track.name} ${track.artists.map((artist) => artist.name).join(' ')} ${track.album?.name ?? ''}`, wanted),
    );
  }, [library, filter]);
  const groups = useMemo(() => group(shown), [shown]);
  const albums = useMemo(() => group(library?.tracks ?? []).filter((entry) => !entry.loose).length, [library]);

  if (!library) {
    return (
      <div className="page">
        <h1 className="page-title-plain">Arquivos locais</h1>
        {query.error ? <LoadError message={query.error.message} retry={query.reload} /> : <SkeletonRows count={10} />}
      </div>
    );
  }

  const reveal = () =>
    post(`${PATH}/reveal`)
      .then(() => invalidate(PATH))
      .catch((error: unknown) =>
        toast(error instanceof ApiError ? error.message : 'Não deu para abrir a pasta.', 'error'),
      );
  const reread = async () => {
    setReading(true);
    try {
      await get(`${PATH}?fresh=1`);
      invalidate(PATH);
    } catch (error) {
      toast(error instanceof ApiError ? error.message : 'Não deu para ler a pasta.', 'error');
    }
    setReading(false);
  };
  const moveTo = async (path: string | null) => {
    setPicking('reading');
    await post(`${PATH}/folder`, { path });
    invalidate(PATH);
  };
  const guard = (work: Promise<void>) =>
    work
      .catch((error: unknown) =>
        toast(error instanceof ApiError ? error.message : 'Não deu para trocar a pasta.', 'error'),
      )
      .finally(() => setPicking('idle'));
  /** In the desktop window the system's own folder dialog picks the folder. */
  const pick = () => {
    setPicking('choosing');
    return guard(
      post<{ path: string | null }>('/api/desktop/pick_folder', { start: library.folder }).then(({ path }) =>
        path ? moveTo(path) : undefined,
      ),
    );
  };
  const reset = () => guard(moveTo(null));
  const busy = picking !== 'idle';
  const changeLabel = native ? 'Escolher pasta' : 'Trocar pasta';
  const choose = native ? (
    <button type="button" className="btn" onClick={() => void pick()} disabled={busy}>
      {picking === 'reading' ? 'Lendo a pasta' : changeLabel}
    </button>
  ) : (
    <button type="button" className="btn" aria-expanded={choosing} onClick={() => setChoosing(!choosing)}>
      {changeLabel}
    </button>
  );
  const facts = [
    plural(library.total, 'faixa', 'faixas'),
    plural(albums, 'álbum', 'álbuns'),
    span(library.duration_ms),
    bytes(library.bytes),
  ];

  return (
    <div className="page">
      <div className="page-bar">
        <h1 className="page-title-plain">Arquivos locais</h1>
        {library.total > 0 && (
          <label className="field field-small page-filter">
            <ListFilter size={15} aria-hidden="true" />
            <input
              type="search"
              value={filter}
              onChange={(event) => setFilter(event.target.value)}
              placeholder="Filtrar por título, artista ou álbum"
              aria-label="Filtrar arquivos locais"
              spellCheck={false}
            />
            {filter && (
              <button type="button" className="field-clear" aria-label="Limpar filtro" onClick={() => setFilter('')}>
                <X size={14} aria-hidden="true" />
              </button>
            )}
          </label>
        )}
      </div>
      {library.total > 0 && <p className="local-facts">{facts.join(' · ')}</p>}

      <div className="local-folder">
        <FolderOpen size={18} aria-hidden="true" />
        <p className="local-path">
          <span className="visually-hidden">Pasta de música: </span>
          {library.folder}
        </p>
        <div className="local-folder-actions">
          {library.exists && (
            <button type="button" className="btn" onClick={() => void reveal()}>
              Abrir pasta
            </button>
          )}
          {choose}
          {native && !library.default && (
            <button type="button" className="btn btn-quiet" onClick={() => void reset()} disabled={busy}>
              Usar pasta padrão
            </button>
          )}
          {library.exists && (
            <button type="button" className="btn btn-quiet" onClick={() => void reread()} disabled={reading}>
              {reading ? 'Lendo a pasta' : 'Atualizar'}
            </button>
          )}
        </div>
      </div>
      {choosing && !native && <FolderForm library={library} close={() => setChoosing(false)} />}

      {!library.exists ? (
        library.default ? (
          <Notice
            icon={FolderOpen}
            title="Sua pasta de música ainda não existe"
            action={
              <button type="button" className="btn btn-primary" onClick={() => void reveal()}>
                Criar e abrir a pasta
              </button>
            }
          >
            O Lazulify procura músicas na pasta acima. Crie a pasta e coloque seus arquivos lá, ou use “{changeLabel}”
            para apontar para onde suas músicas já estão.
          </Notice>
        ) : (
          <Notice
            icon={FolderX}
            title="Não achamos essa pasta"
            action={
              <>
                <button
                  type="button"
                  className="btn btn-primary"
                  onClick={() => (native ? void pick() : setChoosing(true))}
                  disabled={busy}
                >
                  Escolher outra pasta
                </button>
                <button type="button" className="btn" onClick={() => void reset()} disabled={busy}>
                  Voltar para a pasta padrão
                </button>
              </>
            }
          >
            Ela pode ter sido movida, renomeada ou estar em um disco que não está conectado agora. Nada foi apagado.
          </Notice>
        )
      ) : library.total === 0 ? (
        <Notice icon={FileMusic} title="Nenhuma música nesta pasta">
          Coloque aqui arquivos {either.format(library.formats)}. O Lazulify lê título, artista, álbum e capa de cada
          arquivo e monta os álbuns sozinho; subpastas entram junto.
        </Notice>
      ) : groups.length === 0 ? (
        <Notice icon={ListFilter} title={`Nada com “${filter.trim()}”`}>
          Confira a grafia ou limpe o filtro para ver todos os arquivos.
        </Notice>
      ) : (
        <Albums groups={groups} scroller={scroller} />
      )}

      {library.damaged.length > 0 && (
        <Notice
          title={
            library.damaged.length === 1
              ? '1 arquivo não pôde ser lido'
              : `${library.damaged.length} arquivos não puderam ser lidos`
          }
        >
          Eles podem estar corrompidos ou incompletos, e ficaram fora da lista. O resto da pasta foi lido normalmente.
          <span className="local-damaged">
            {library.damaged.slice(0, 6).map((file) => (
              <span key={file.path}>{file.path}</span>
            ))}
            {library.damaged.length > 6 && <span>e mais {library.damaged.length - 6}</span>}
          </span>
        </Notice>
      )}
      {library.untagged > 0 && (
        <p className="fineprint">
          {library.untagged === 1
            ? '1 faixa estava sem título nas tags: o nome veio do arquivo e da pasta.'
            : `${library.untagged} faixas estavam sem título nas tags: os nomes vieram dos arquivos e das pastas.`}
        </p>
      )}
    </div>
  );
}
