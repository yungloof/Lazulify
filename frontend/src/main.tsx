import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import '@fontsource-variable/onest/wght.css';
import '@fontsource-variable/bricolage-grotesque/wght.css';
import './styles/tokens.css';
import './styles/base.css';
import './styles/shell.css';
import './styles/content.css';
import './styles/layers.css';
import './lib/settings';
import { App } from './App';
import { Crash } from './components/Crash';
import { installShortcuts } from './lib/keys';
import { connect } from './lib/socket';
import { startWarming } from './lib/warm';

connect();
installShortcuts();
startWarming();

createRoot(document.getElementById('root') as HTMLElement).render(
  <StrictMode>
    <Crash what="O Lazulify">
      <App />
    </Crash>
  </StrictMode>,
);
