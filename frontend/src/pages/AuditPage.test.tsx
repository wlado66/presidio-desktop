import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import '../i18n';
import { mockApi } from '../testUtils';
import { AuditPage } from './AuditPage';

afterEach(() => vi.unstubAllGlobals());

test('pokazuje statystyki i wpisy, filtruje po operacji', async () => {
  const fetchMock = mockApi({
    'GET /api/audit/stats': () => ({
      days: 30,
      operations: { export_document: 3, login: 5 },
      entities: { PL_PESEL: 12, PERSON: 7 },
      users: { 'jan.kowalski': 8 },
    }),
    'GET /api/audit': () => ({
      total: 1,
      entries: [
        {
          id: 1,
          at: '2026-11-28T10:00:00Z',
          user: 'jan.kowalski',
          operation: 'export_document',
          filename: 'umowa.docx',
          counts: { PL_PESEL: 2 },
          success: true,
        },
      ],
    }),
  });
  render(<AuditPage />);
  expect(await screen.findByText('umowa.docx')).toBeInTheDocument();
  expect(screen.getByText('PL_PESEL: 2')).toBeInTheDocument();
  expect(screen.getAllByText('Eksport dokumentu').length).toBeGreaterThan(0);
  expect(screen.getByText('1–1 z 1')).toBeInTheDocument();

  fireEvent.click(screen.getByRole('combobox', { name: 'Operacja' }));
  fireEvent.click(await screen.findByRole('option', { name: 'Deanonimizacja' }));
  await waitFor(() =>
    expect(fetchMock.mock.calls.some(([u]) => String(u).includes('operation=deanonymize'))).toBe(
      true,
    ),
  );
});
