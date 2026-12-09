export type ArtistRef = { name: string; uri: string | null };

/** Where a track's sound comes from. Players play this and ask nothing else. */
export type Source =
  | { kind: 'web'; url: string }
  | { kind: 'local'; url: string; path: string; size: number; format: string };

export type Track = {
  type: 'track';
  uri: string;
  id: string;
  name: string;
  artists: ArtistRef[];
  album: { name: string; uri: string | null; artist?: string; year?: number | null } | null;
  image: string | null;
  image_lg: string | null;
  color: string | null;
  duration_ms: number;
  explicit: boolean;
  playable: boolean;
  /** Present on tracks listed from the music folder. */
  source?: Source;
  tagged?: boolean;
  playcount?: number;
  number?: number;
  disc?: number;
  saved?: boolean;
  uid?: string;
  added_at?: string;
  bpm?: number;
  key?: string;
  camelot?: string;
  provider?: string;
};

export type CardKind = 'album' | 'artist' | 'playlist' | 'collection';

export type Card = {
  type: CardKind | string;
  uri: string;
  id: string;
  name: string;
  image: string | null;
  image_lg?: string | null;
  color?: string | null;
  artists?: ArtistRef[];
  year?: number | null;
  kind?: string;
  description?: string;
  owner?: { name: string; uri: string | null };
  subtitle?: string;
  verified?: boolean;
  /** Pinned in Spotify's own library. */
  pinned?: boolean;
};

export type Album = Card & {
  date: string | null;
  label: string;
  copyright: string[];
  total: number;
  duration_ms: number;
  saved: boolean;
  tracks: Track[];
  more: Card[];
};

export type Artist = Card & {
  /** The wide photo at the top of the artist's page, when there is one. */
  header?: string | null;
  followers: number | null;
  monthly_listeners: number | null;
  world_rank: number | null;
  bio: string;
  saved: boolean;
  top_tracks: Track[];
  popular: Card[];
  albums: Card[];
  singles: Card[];
  compilations: Card[];
  related: Card[];
  cities: { city: string; country: string; listeners: number }[];
};

export type Playlist = Card & {
  followers: number | null;
  total: number;
  offset: number;
  tracks: Track[];
};

export type Liked = { total: number; offset: number; tracks: Track[]; context: string };

export type SearchResults = {
  query: string;
  tracks: Track[];
  artists: Card[];
  albums: Card[];
  playlists: Card[];
};

export type HomeSection = {
  id: string;
  title: string;
  kind: 'cards' | 'tracks';
  items: (Card | Track)[];
  context?: string;
};

export type Home = { sections: HomeSection[] };

export type LibraryPage = {
  items: Card[];
  total: number;
  offset: number;
  /** Where the next page starts, or null on the last one. */
  next?: number | null;
  filters: { id: string; name: string }[];
};

export type LocalLibrary = {
  folder: string;
  default: boolean;
  exists: boolean;
  total: number;
  bytes: number;
  duration_ms: number;
  untagged: number;
  tracks: Track[];
  damaged: { path: string; name: string }[];
  formats: string[];
};

export type StatsRange = 'short_term' | 'medium_term' | 'long_term';
export type Stats = { range: StatsRange; tracks: Track[]; artists: Card[]; demo?: boolean };

export type LyricLine = { t: number | null; text: string };
export type Lyrics = { synced: boolean; provider: string; lines: LyricLine[] };

export type Device = { id: string; name: string; type: string; volume: number | null; active: boolean };

export type PlayerStatus = 'ready' | 'idle' | 'no_device' | 'connecting' | 'offline' | 'signed_out';
export type RepeatMode = 'off' | 'context' | 'track';

export type PlayerState = {
  demo: boolean;
  status: PlayerStatus;
  message: string;
  devices: Device[];
  device: Device | null;
  track: Track | null;
  is_playing: boolean;
  position_ms: number;
  duration_ms: number;
  speed: number;
  shuffle: boolean;
  repeat: RepeatMode;
  context_uri: string | null;
  allows: Partial<Record<'pause' | 'resume' | 'seek' | 'next' | 'previous' | 'shuffle' | 'repeat', boolean>>;
  queue: Track[];
  history: Track[];
  liked: boolean | null;
  sleep_remaining: number | null;
};

export type User = {
  username: string;
  name: string;
  image: string | null;
  country: string | null;
  premium: boolean | null;
  plan: string | null;
};

export type Session = {
  signed_in: boolean;
  demo: boolean;
  user: User | null;
  version: string;
  desktop: { available: boolean; engine?: boolean; engine_visible?: boolean };
  audio_engine: boolean;
};

export type ApiFailure = { error: string; message: string };
