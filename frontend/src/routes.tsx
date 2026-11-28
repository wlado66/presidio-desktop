import {
  AppsListDetailRegular,
  BoardRegular,
  DocumentRegular,
  HistoryRegular,
  ImageRegular,
  LockOpenRegular,
  QuestionCircleRegular,
  SettingsRegular,
  ShieldTaskRegular,
  StackRegular,
  TableRegular,
  TextDescriptionRegular,
} from '@fluentui/react-icons';
import type { ReactElement } from 'react';

export interface AppRoute {
  path: string;
  key: string;
  icon: ReactElement;
}

/** Ekrany z planu (CLAUDE.md, sekcja „Ekrany”). */
export const ROUTES: AppRoute[] = [
  { path: '/', key: 'dashboard', icon: <BoardRegular /> },
  { path: '/tekst', key: 'text', icon: <TextDescriptionRegular /> },
  { path: '/dokumenty', key: 'documents', icon: <DocumentRegular /> },
  { path: '/obrazy', key: 'images', icon: <ImageRegular /> },
  { path: '/tabele', key: 'tables', icon: <TableRegular /> },
  { path: '/wsadowo', key: 'batch', icon: <StackRegular /> },
  { path: '/deanonimizacja', key: 'deanonymize', icon: <LockOpenRegular /> },
  { path: '/profile', key: 'profiles', icon: <AppsListDetailRegular /> },
  { path: '/rozpoznawacze', key: 'recognizers', icon: <ShieldTaskRegular /> },
  { path: '/ustawienia', key: 'settings', icon: <SettingsRegular /> },
  { path: '/audyt', key: 'audit', icon: <HistoryRegular /> },
  { path: '/pomoc', key: 'help', icon: <QuestionCircleRegular /> },
];
