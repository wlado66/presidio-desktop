import {
  Button,
  Caption1,
  Card,
  Checkbox,
  Dropdown,
  Field,
  Input,
  Option,
  Textarea,
  makeStyles,
  tokens,
} from '@fluentui/react-components';
import { DeleteRegular, SaveRegular } from '@fluentui/react-icons';
import { useCallback, useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import {
  EMPTY_NOTE,
  notesApi,
  type NoteBasis,
  type NoteOptions,
  type SavedFootnote,
} from '../api/client';

const useStyles = makeStyles({
  card: { display: 'flex', flexDirection: 'column', gap: '10px', minWidth: 0 },
  row: { display: 'flex', gap: '12px', flexWrap: 'wrap', alignItems: 'flex-end' },
  grow: { flexGrow: 1, minWidth: '220px' },
  preview: {
    whiteSpace: 'pre-wrap',
    fontStyle: 'italic',
    padding: '8px 12px',
    borderLeft: `3px solid ${tokens.colorBrandStroke1}`,
    backgroundColor: tokens.colorNeutralBackground2,
  },
});

const BASES: NoteBasis[] = ['privacy', 'business', 'statutory'];

/** Ustawienia przypisu wczytane z preferencji użytkownika; zapis przy eksporcie. */
export function useNoteOptions() {
  const [note, setNote] = useState<NoteOptions>(EMPTY_NOTE);
  useEffect(() => {
    notesApi
      .preferences()
      .then(setNote)
      .catch(() => setNote(EMPTY_NOTE));
  }, []);
  const persist = useCallback((n: NoteOptions) => notesApi.savePreferences(n).catch(() => n), []);
  return { note, setNote, persist };
}

interface Props {
  value: NoteOptions;
  onChange: (n: NoteOptions) => void;
}

export function NoteEditor({ value, onChange }: Props) {
  const styles = useStyles();
  const { t } = useTranslation();
  const [saved, setSaved] = useState<SavedFootnote[]>([]);
  const [custom, setCustom] = useState(value.custom_text.trim() !== '');
  const [saveName, setSaveName] = useState('');
  const [preview, setPreview] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);

  const loadSaved = useCallback(() => {
    notesApi
      .footnotes()
      .then(setSaved)
      .catch(() => setSaved([]));
  }, []);
  useEffect(loadSaved, [loadSaved]);
  useEffect(() => {
    if (value.custom_text.trim()) setCustom(true);
  }, [value.custom_text]);

  useEffect(() => {
    const active = value.udip || (custom && value.custom_text.trim());
    if (!active || (value.udip && !value.person.trim())) {
      setPreview([]);
      return;
    }
    const handle = setTimeout(() => {
      notesApi
        .preview({ ...value, custom_text: custom ? value.custom_text : '' })
        .then((r) => setPreview(r.lines))
        .catch(() => setPreview([]));
    }, 300);
    return () => clearTimeout(handle);
  }, [value, custom]);

  const set = (patch: Partial<NoteOptions>) => onChange({ ...value, ...patch });

  const saveFootnote = async () => {
    setError(null);
    try {
      await notesApi.createFootnote(saveName.trim(), value.custom_text);
      setSaveName('');
      loadSaved();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  };

  return (
    <Card className={styles.card}>
      <Checkbox
        checked={value.udip}
        onChange={(_, d) => set({ udip: !!d.checked })}
        label={t('note.udip')}
      />
      {value.udip && (
        <div className={styles.row}>
          <Field label={t('note.person')} required className={styles.grow}>
            <Input value={value.person} onChange={(_, d) => set({ person: d.value })} />
          </Field>
          <Field label={t('note.basis')} className={styles.grow}>
            <Dropdown
              value={t(`note.basis_${value.basis}`)}
              selectedOptions={[value.basis]}
              onOptionSelect={(_, d) => set({ basis: d.optionValue as NoteBasis })}
            >
              {BASES.map((b) => (
                <Option key={b} value={b} text={t(`note.basis_${b}`)}>
                  {t(`note.basis_${b}`)}
                </Option>
              ))}
            </Dropdown>
          </Field>
          {value.basis === 'statutory' && (
            <Field label={t('note.secret_name')} className={styles.grow}>
              <Input
                value={value.secret_name}
                placeholder={t('note.secret_placeholder')}
                onChange={(_, d) => set({ secret_name: d.value })}
              />
            </Field>
          )}
        </div>
      )}
      <Checkbox
        checked={custom}
        onChange={(_, d) => {
          setCustom(!!d.checked);
          if (!d.checked) set({ custom_text: '' });
        }}
        label={t('note.custom')}
      />
      {custom && (
        <>
          {saved.length > 0 && (
            <div className={styles.row}>
              <Field label={t('note.saved')} className={styles.grow}>
                <Dropdown
                  placeholder={t('note.saved_pick')}
                  onOptionSelect={(_, d) => {
                    const f = saved.find((x) => String(x.id) === d.optionValue);
                    if (f) set({ custom_text: f.text });
                  }}
                >
                  {saved.map((f) => (
                    <Option key={f.id} value={String(f.id)} text={f.name}>
                      {f.name}
                    </Option>
                  ))}
                </Dropdown>
              </Field>
              {saved
                .filter((f) => f.text === value.custom_text)
                .map((f) => (
                  <Button
                    key={f.id}
                    icon={<DeleteRegular />}
                    onClick={() => void notesApi.deleteFootnote(f.id).then(loadSaved)}
                  >
                    {t('note.delete_saved', { name: f.name })}
                  </Button>
                ))}
            </div>
          )}
          <Field label={t('note.custom_text')} hint={t('note.custom_hint')}>
            <Textarea
              value={value.custom_text}
              resize="vertical"
              onChange={(_, d) => set({ custom_text: d.value })}
            />
          </Field>
          <div className={styles.row}>
            <Field label={t('note.save_as')} className={styles.grow}>
              <Input value={saveName} onChange={(_, d) => setSaveName(d.value)} />
            </Field>
            <Button
              icon={<SaveRegular />}
              disabled={!saveName.trim() || !value.custom_text.trim()}
              onClick={() => void saveFootnote()}
            >
              {t('note.save')}
            </Button>
          </div>
          {error && <Caption1>{error}</Caption1>}
        </>
      )}
      {preview.length > 0 && (
        <Field label={t('note.preview')}>
          <div className={styles.preview}>{preview.join('\n')}</div>
        </Field>
      )}
    </Card>
  );
}

/** Opcje do wysłania przy eksporcie (null = bez przypisu). */
export function noteForExport(n: NoteOptions): NoteOptions | null {
  const out = { ...n, custom_text: n.custom_text.trim() };
  return out.udip || out.custom_text ? out : null;
}
