import React from 'react';
import ReactDOM from 'react-dom/client';
import { HashRouter } from 'react-router-dom';
import { Provider } from './services/store';
import App from './App';
import './styles/global.css';
ReactDOM.createRoot(document.getElementById('root')!).render(<React.StrictMode><HashRouter><Provider><App/></Provider></HashRouter></React.StrictMode>);
