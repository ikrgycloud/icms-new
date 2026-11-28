import '@fontsource-variable/dm-sans';
import '@fontsource-variable/manrope';
import './app/i18n';
import './styles.css';
import { createRoot } from 'react-dom/client';
import { App } from './app/App';

createRoot(document.getElementById('root')!).render(<App />);
