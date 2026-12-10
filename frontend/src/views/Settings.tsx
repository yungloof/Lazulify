import { useState, type FormEvent, type ReactNode } from 'react';
import { ApiError, invalidate, post, useQuery } from '../lib/api';
import { useTitle } from '../lib/hooks';
import { usePageReady } from '../lib/perf';
import { shortcuts } from '../lib/keys';
import {
  columnNames,
  themes,
  useSettings,
  veins,
  type Column,
  type Density,
  type LyricSize,
  type Motion,
  type Sidebar,
} from '../lib/settings';
import { command, useStore } from '../lib/store';
import type { Session } from '../lib/types';
import { deviceIcon } from '../components/Devices';

function Group({ id, title, note, children }: { id: string; title: string; note?: string; children: ReactNode }) {
  return (
    <section className="set-group" aria-labelledby={id}>
      <div className="set-group-head">
        <h2 id={id} className="section-title">
          {title}
        </h2>
        {note && <p className="set-note">{note}</p>}
      </div>
      <div className="set-body">{children}</div>
    </section>
  );
}

function Row({ label, note, children }: { label: string; note?: string; children: ReactNode }) {
  return (
    <div className="set-row">
      <div className="set-label">
        <span>{label}</span>
        {note && <small>{note}</small>}
      </div>
      <div className="set-control">{children}</div>
    </div>
  );
}

function Switch({ checked, onChange, label }: { checked: boolean; onChange: (value: boolean) => void; label: string }) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label={label}
      className={`switch${checked ? ' is-on' : ''}`}
      onClick={() => onChange(!checked)}
    >
      <span />
    </button>
  );
}

function Segmented<T extends string>({
  value,
  options,
  onChange,
  label,
}: {
  value: T;
  options: { id: T; name: string }[];
  onChange: (value: T) => void;
  label: string;
}) {
  return (
    <div className="segmented" role="radiogroup" aria-label={label}>
      {options.map((option) => (
        <button
          key={option.id}
          type="button"
          role="radio"
          aria-checked={option.id === value}
          className={option.id === value ? 'is-on' : ''}
          onClick={() => onChange(option.id)}
        >
          {option.name}
        </button>
      ))}
    </div>
  );
}

function AccountGroup({ session }: { session: Session }) {
  const toast = useStore((state) => state.toast);
  const [cookie, setCookie] = useState('');
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState('');

  if (session.demo) {
    return (
      <Group id="set-account" title="Conta">
        <p className="set-text">
          Você está no modo demonstração: a reprodução é simulada, sem conta e sem áudio. Feche e abra o Lazulify sem a
          opção <code>--demo</code> para entrar com sua conta do Spotify.
        </p>
      </Group>
    );
  }

  if (session.signed_in && session.user) {
    const user = session.user;
    const signOut = async () => {
      setBusy(true);
      try {
        await post('/api/session/logout');
        toast('Você saiu da conta.');
      } catch (error) {
        toast(error instanceof ApiError ? error.message : 'Não deu para sair agora.', 'error');
      } finally {
        setBusy(false);
      }
    };
    return (
      <Group id="set-account" title="Conta">
        <Row
          label={user.name}
          note={[user.plan ?? (user.premium ? 'Premium' : null), user.country].filter(Boolean).join(' · ') || 'Conta do Spotify'}
        >
          <button type="button" className="btn" onClick={() => void signOut()} disabled={busy}>
            Sair da conta
          </button>
        </Row>
        {user.premium === false && (
          <p className="set-text">
            Contas gratuitas têm controle remoto limitado pelo Spotify: pular e escolher faixas pode não funcionar em
            todos os aparelhos.
          </p>
        )}
      </Group>
    );
  }

  const desktopLogin = async () => {
    setBusy(true);
    setProblem('');
    try {
      await post('/api/desktop/login');
    } catch (error) {
      setProblem(error instanceof ApiError ? error.message : 'Não deu para abrir a janela de login.');
    } finally {
      setBusy(false);
    }
  };

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setProblem('');
    try {
      await post('/api/session/cookie', { cookie });
      setCookie('');
      toast('Conta conectada.');
    } catch (error) {
      setProblem(error instanceof ApiError ? error.message : 'Não deu para validar essa sessão.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <Group id="set-account" title="Conta">
      {session.desktop.available ? (
        <>
          <p className="set-text">
            O login acontece na página oficial do Spotify, em uma janela à parte. O Lazulify nunca vê sua senha: ele só
            guarda a sessão dessa janela, neste computador.
          </p>
          <div className="set-actions">
            <button type="button" className="btn btn-primary" onClick={() => void desktopLogin()} disabled={busy}>
              Entrar com Spotify
            </button>
          </div>
        </>
      ) : (
        <>
          <p className="set-text">
            No navegador, o Lazulify não consegue abrir a janela de login. Abra o aplicativo de desktop para entrar com
            um clique, ou cole aqui o cookie <code>sp_dc</code> de uma sessão sua em open.spotify.com. Trate esse valor
            como uma senha: ele fica só neste computador.
          </p>
          <form className="set-form" onSubmit={(event) => void submit(event)}>
            <label className="set-field">
              <span>Cookie sp_dc</span>
              <input
                type="password"
                value={cookie}
                onChange={(event) => setCookie(event.target.value)}
                autoComplete="off"
                spellCheck={false}
                aria-invalid={!!problem}
                aria-describedby={problem ? 'cookie-problem' : undefined}
              />
            </label>
            <button type="submit" className="btn btn-primary" disabled={busy || !cookie.trim()}>
              {busy ? 'Conferindo' : 'Conectar conta'}
            </button>
          </form>
        </>
      )}
      {problem && (
        <p className="set-problem" id="cookie-problem" role="alert">
          {problem}
        </p>
      )}
    </Group>
  );
}

function AudioGroup({ session }: { session: Session }) {
  const devices = useStore((state) => state.player.devices);
  const status = useStore((state) => state.player.status);
  const toast = useStore((state) => state.toast);
  const [engine, setEngine] = useState(session.audio_engine);

  const setEngineOn = async (enabled: boolean) => {
    setEngine(enabled);
    try {
      await post(enabled ? '/api/desktop/engine_on' : '/api/desktop/engine_off');
    } catch (error) {
      setEngine(!enabled);
      toast(error instanceof ApiError ? error.message : 'Não deu para mudar o motor de áudio.', 'error');
    }
  };

  return (
    <Group
      id="set-audio"
      title="Áudio"
      note="O Lazulify controla aparelhos com o Spotify aberto. O som sai sempre de um player oficial do Spotify."
    >
      {session.desktop.available && (
        <Row
          label="Motor de áudio do Lazulify"
          note="Mantém o player oficial do Spotify aberto em uma janela minimizada, para o som sair deste computador."
        >
          <Switch checked={engine} onChange={(value) => void setEngineOn(value)} label="Motor de áudio do Lazulify" />
        </Row>
      )}
      <Row
        label="Aparelhos disponíveis"
        note={
          status === 'signed_out'
            ? 'Entre com sua conta para ver seus aparelhos.'
            : devices.length === 0
              ? 'Nenhum encontrado. Abra o Spotify em algum aparelho.'
              : undefined
        }
      >
        <button type="button" className="btn" onClick={() => void command('refresh')} disabled={status === 'signed_out'}>
          Procurar de novo
        </button>
      </Row>
      {devices.length > 0 && (
        <ul className="set-devices">
          {devices.map((device) => {
            const Icon = deviceIcon(device);
            return (
              <li key={device.id}>
                <Icon size={18} aria-hidden="true" />
                <span>{device.name}</span>
                <small>{device.active ? 'Tocando aqui' : 'Disponível'}</small>
              </li>
            );
          })}
        </ul>
      )}
    </Group>
  );
}

type LyricSource = { id: string; name: string; on: boolean };

const sourceNotes: Record<string, string> = {
  lrclib: 'Base aberta mantida pela comunidade, com letras sincronizadas. É a que mais acerta.',
  kugou:
    'Serviço chinês de música com muitas letras sincronizadas, inclusive brasileiras. Quando só existe uma transcrição feita por máquina, o crédito da letra avisa.',
  netease: 'Serviço chinês de música, com letras sincronizadas de muito pop internacional. Responde de forma irregular.',
  lyricsovh: 'Só o texto, sem marcação de tempo. Entra quando nenhuma outra fonte tem a letra.',
};

/** Which public services may be asked when Spotify (or the file) has no lyrics. */
function LyricSources() {
  const toast = useStore((state) => state.toast);
  const sources = useQuery<{ sources: LyricSource[] }>('/api/lyric-sources', 60_000);
  const [busy, setBusy] = useState('');
  const flip = async (source: LyricSource) => {
    setBusy(source.id);
    try {
      await post('/api/lyric-sources', { id: source.id, on: !source.on });
      invalidate('/api/lyric-sources');
      // A track that came up empty gets another look with the new set of sources.
      invalidate('/api/lyrics/');
    } catch (error) {
      toast(error instanceof ApiError ? error.message : 'Não deu para mudar as fontes de letra.', 'error');
    } finally {
      setBusy('');
    }
  };
  if (sources.error) return <p className="set-text">{sources.error.message}</p>;
  return (
    <>
      {(sources.data?.sources ?? []).map((source) => (
        <Row key={source.id} label={source.name} note={sourceNotes[source.id]}>
          <Switch
            checked={busy === source.id ? !source.on : source.on}
            onChange={() => void flip(source)}
            label={`Buscar letra em ${source.name}`}
          />
        </Row>
      ))}
    </>
  );
}

export function SettingsView() {
  useTitle('Configurações');
  usePageReady(true);
  const session = useStore((state) => state.session);
  const settings = useSettings();

  return (
    <div className="page page-narrow">
      <h1 className="page-title-plain">Configurações</h1>

      {session && <AccountGroup session={session} />}
      {session && <AudioGroup session={session} />}

      <Group id="set-look" title="Aparência">
        <Row label="Tema">
          <div className="swatches" role="radiogroup" aria-label="Tema">
            {themes.map((theme) => (
              <button
                key={theme.id}
                type="button"
                role="radio"
                aria-checked={settings.theme === theme.id}
                className={`swatch${settings.theme === theme.id ? ' is-on' : ''}`}
                onClick={() => settings.set({ theme: theme.id })}
              >
                <span className="swatch-chip" aria-hidden="true">
                  {theme.swatch.map((color) => (
                    <i key={color} style={{ background: color }} />
                  ))}
                </span>
                <span className="swatch-name">{theme.name}</span>
                <small>{theme.note}</small>
              </button>
            ))}
          </div>
        </Row>
        <Row label="Veio" note="A cor que marca o que está tocando: a linha de progresso e a faixa atual.">
          <div className="veins" role="radiogroup" aria-label="Cor do veio">
            {veins.map((vein) => (
              <button
                key={vein.id}
                type="button"
                role="radio"
                aria-checked={settings.vein === vein.id}
                className={`vein-pick${settings.vein === vein.id ? ' is-on' : ''}`}
                onClick={() => settings.set({ vein: vein.id })}
              >
                <i style={{ background: vein.color }} aria-hidden="true" />
                {vein.name}
              </button>
            ))}
          </div>
        </Row>
        <Row label="Cor da capa" note="Tinge os destaques das páginas com a cor da capa, no lugar do ultramar.">
          <Switch checked={settings.adaptive} onChange={(adaptive) => settings.set({ adaptive })} label="Cor da capa nos destaques" />
        </Row>
        <Row
          label="Barra lateral"
          note="Fixados mostra só o que você escolheu deixar à mão. Biblioteca inteira lista tudo que você salvou, como no Spotify."
        >
          <Segmented<Sidebar>
            label="Barra lateral"
            value={settings.sidebar}
            onChange={(sidebar) => settings.set({ sidebar })}
            options={[
              { id: 'fixados', name: 'Fixados' },
              { id: 'biblioteca', name: 'Biblioteca inteira' },
            ]}
          />
        </Row>
        <Row label="Densidade" note="Altura das linhas nas listas e tamanho dos cabeçalhos de álbum, artista e playlist.">
          <Segmented<Density>
            label="Densidade"
            value={settings.density}
            onChange={(density) => settings.set({ density })}
            options={[
              { id: 'conforto', name: 'Confortável' },
              { id: 'compacta', name: 'Compacta' },
            ]}
          />
        </Row>
        <Row label="Tamanho da letra" note="Vale para o painel de letra e para a tela imersiva.">
          <Segmented<LyricSize>
            label="Tamanho da letra"
            value={settings.lyricSize}
            onChange={(lyricSize) => settings.set({ lyricSize })}
            options={[
              { id: 'p', name: 'Pequena' },
              { id: 'm', name: 'Média' },
              { id: 'g', name: 'Grande' },
            ]}
          />
        </Row>
        <Row label="Movimento" note="Reduzido tira as transições e a rolagem suave da letra.">
          <Segmented<Motion>
            label="Movimento"
            value={settings.motion}
            onChange={(motion) => settings.set({ motion })}
            options={[
              { id: 'sistema', name: 'Seguir o sistema' },
              { id: 'reduzido', name: 'Reduzido' },
            ]}
          />
        </Row>
        <Row label="Canvas na tela imersiva" note="Mostra o vídeo curto em loop da faixa, quando o artista publicou um.">
          <Switch checked={settings.canvas} onChange={(canvas) => settings.set({ canvas })} label="Canvas na tela imersiva" />
        </Row>
      </Group>

      <Group
        id="set-lyrics"
        title="Letra"
        note="A letra do Spotify, ou a que vem dentro do arquivo local, é sempre a primeira. Só quando ela falta ou não tem marcação de tempo o Lazulify pergunta às fontes ligadas abaixo, na ordem em que aparecem, enviando o nome da faixa, o artista, o álbum e a duração. Genius e Letras não entram: eles só respondem a navegadores."
      >
        <LyricSources />
        <Row label="Desfocar linhas distantes" note="No painel e na tela imersiva, só a linha cantada e as vizinhas ficam nítidas.">
          <Switch
            checked={settings.lyricBlur}
            onChange={(lyricBlur) => settings.set({ lyricBlur })}
            label="Desfocar linhas distantes da letra"
          />
        </Row>
      </Group>

      <Group id="set-columns" title="Colunas das listas" note="As colunas somem sozinhas quando a janela fica estreita.">
        {(Object.keys(columnNames) as Column[]).map((column) => (
          <Row key={column} label={columnNames[column]}>
            <Switch
              checked={settings.columns[column]}
              onChange={() => settings.toggleColumn(column)}
              label={`Mostrar coluna ${columnNames[column]}`}
            />
          </Row>
        ))}
      </Group>

      <Group id="set-keys" title="Atalhos de teclado">
        <dl className="keys">
          {shortcuts.map((shortcut) => (
            <div key={shortcut.keys}>
              <dt>
                {shortcut.keys.split(' ').map((key) => (
                  <kbd key={key}>{key}</kbd>
                ))}
              </dt>
              <dd>{shortcut.does}</dd>
            </div>
          ))}
        </dl>
      </Group>

      <Group id="set-about" title="Sobre">
        <p className="set-text">
          Lazulify {session?.version ?? ''}. Software livre sob a licença GPL-3.0, construído sobre a biblioteca SpotAPI.
          Não é afiliado ao Spotify nem endossado por ele, e usa interfaces não oficiais que podem mudar sem aviso.
        </p>
        <div className="set-actions">
          <button type="button" className="btn" onClick={settings.reset}>
            Restaurar aparência padrão
          </button>
        </div>
      </Group>
    </div>
  );
}
