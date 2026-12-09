import { Moon } from 'lucide-react';
import { sleepTimer } from '../lib/actions';
import { remaining } from '../lib/format';
import { useStore } from '../lib/store';
import { openMenu } from './Menu';
import { IconButton } from './ui';

/** Stop the music after a while. Lit while a timer is running. */
export function SleepButton() {
  const left = useStore((state) => state.player.sleep_remaining);
  const signedOut = useStore((state) => state.player.status === 'signed_out');
  const active = left != null && left > 0;
  return (
    <IconButton
      icon={Moon}
      label={active ? `Timer de sono: faltam ${remaining(left)}` : 'Timer de sono'}
      pressed={active}
      disabled={signedOut}
      onClick={(event) =>
        openMenu(
          event,
          [
            ...[15, 30, 45, 60, 90].map((minutes) => ({
              label: `Parar em ${minutes} min`,
              run: () => void sleepTimer(minutes * 60),
            })),
            null,
            { label: 'Desligar timer', run: () => void sleepTimer(null), disabled: !active },
          ],
          'Timer de sono',
        )
      }
    />
  );
}
