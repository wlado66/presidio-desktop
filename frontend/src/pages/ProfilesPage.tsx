import {
  Badge,
  Button,
  Checkbox,
  Dropdown,
  Field,
  Input,
  MessageBar,
  MessageBarBody,
  Option,
  Slider,
  Subtitle2,
  Switch,
  Textarea,
  Title2,
  makeStyles,
  tokens,
} from '@fluentui/react-components';
import {
  AddRegular,
  ArrowDownloadRegular,
  ArrowUploadRegular,
  CopyRegular,
  DeleteRegular,
  SaveRegular,
} from '@fluentui/react-icons';
import { useEffect, useMemo, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { api, emptyProfile, type Profile, type ProfileData } from '../api/client';
import { OperatorEditor } from '../components/OperatorEditor';
import { SPECIAL_CATEGORY_ENTITIES, entityLabel } from '../entities';
import { useEntities, useProfiles } from '../hooks';

const useStyles = makeStyles({
  layout: {
    display: 'grid',
    gap: '24px',
    gridTemplateColumns: 'minmax(220px, 280px) 1fr',
    alignItems: 'start',
  },
  list: { display: 'grid', gap: '4px' },
  item: { justifyContent: 'flex-start', textAlign: 'left' },
  editor: { display: 'grid', gap: '16px', maxWidth: '900px' },
  row: { display: 'flex', flexWrap: 'wrap', gap: '8px', alignItems: 'center' },
  entities: {
    display: 'grid',
    gridTemplateColumns: 'repeat(auto-fill, minmax(220px, 1fr))',
    gap: '0 12px',
  },
  rule: {
    display: 'flex',
    flexWrap: 'wrap',
    gap: '12px',
    alignItems: 'flex-end',
    padding: '8px',
    borderRadius: tokens.borderRadiusMedium,
    border: `1px solid ${tokens.colorNeutralStroke2}`,
  },
});

const lines = (v: string) =>
  v
    .split('\n')
    .map((s) => s.trim())
    .filter(Boolean);

function stripMeta(p: Profile): ProfileData {
  const { id: _id, builtin: _builtin, ...data } = p;
  return data;
}

function download(name: string, content: string) {
  const url = URL.createObjectURL(new Blob([content], { type: 'application/x-yaml' }));
  const a = document.createElement('a');
  a.href = url;
  a.download = name;
  a.click();
  URL.revokeObjectURL(url);
}

export function ProfilesPage() {
  const styles = useStyles();
  const { t } = useTranslation();
  const { profiles, reload } = useProfiles();
  const [selectedId, setSelectedId] = useState<number | 'new' | null>(null);
  const [draft, setDraft] = useState<ProfileData | null>(null);
  const [message, setMessage] = useState<{ intent: 'success' | 'error'; text: string } | null>(
    null,
  );
  const fileRef = useRef<HTMLInputElement>(null);
  const allEntities = useEntities(draft?.language ?? 'pl');
  // Typy z art. 9 RODO są osobną grupą (przełącznik „Dane szczególnej kategorii”).
  const entities = useMemo(
    () => allEntities.filter((e) => !SPECIAL_CATEGORY_ENTITIES.includes(e)),
    [allEntities],
  );

  const current = typeof selectedId === 'number' ? profiles.find((p) => p.id === selectedId) : null;
  const readOnly = current?.builtin ?? false;

  useEffect(() => {
    if (selectedId === null && profiles.length) setSelectedId(profiles[0].id);
  }, [profiles, selectedId]);

  useEffect(() => {
    if (current) setDraft(stripMeta(current));
  }, [current]);

  const update = (patch: Partial<ProfileData>) => setDraft((d) => (d ? { ...d, ...patch } : d));
  const ok = (text: string) => setMessage({ intent: 'success', text });
  const fail = (e: unknown) =>
    setMessage({ intent: 'error', text: t('common.error', { message: (e as Error).message }) });

  const save = async () => {
    if (!draft) return;
    try {
      const saved =
        selectedId === 'new' || selectedId === null
          ? await api.createProfile(draft)
          : await api.updateProfile(selectedId, draft);
      await reload();
      setSelectedId(saved.id);
      ok(t('profiles.saved'));
    } catch (e) {
      fail(e);
    }
  };

  const remove = async () => {
    if (!current || !window.confirm(t('profiles.confirm_delete', { name: current.name }))) return;
    try {
      await api.deleteProfile(current.id);
      await reload();
      setSelectedId(null);
      ok(t('profiles.deleted'));
    } catch (e) {
      fail(e);
    }
  };

  const startNew = (base?: ProfileData) => {
    setSelectedId('new');
    setDraft(
      base
        ? { ...base, name: `${base.name} (${t('profiles.copy_suffix')})` }
        : emptyProfile(t('profiles.new_name')),
    );
    setMessage(null);
  };

  const exportYaml = async () => {
    if (!current) return;
    try {
      download(`${current.name}.yaml`, await api.exportProfile(current.id));
    } catch (e) {
      fail(e);
    }
  };

  const importYaml = async (file: File) => {
    try {
      const imported = await api.importProfile(await file.text());
      await reload();
      setSelectedId(imported.id);
      ok(t('profiles.imported', { name: imported.name }));
    } catch (e) {
      fail(e);
    }
  };

  const selectedEntities = draft?.entities;
  const toggleEntity = (entity: string, checked: boolean) => {
    if (!draft) return;
    const base = draft.entities ?? entities;
    update({
      entities: checked ? [...new Set([...base, entity])] : base.filter((e) => e !== entity),
    });
  };
  const ruleEntities = allEntities.filter((e) => !(draft?.operators && e in draft.operators));

  return (
    <section style={{ display: 'grid', gap: 16 }}>
      <Title2 as="h1">{t('nav.profiles')}</Title2>
      {message && (
        <MessageBar intent={message.intent}>
          <MessageBarBody>{message.text}</MessageBarBody>
        </MessageBar>
      )}
      <div className={styles.layout}>
        <nav className={styles.list} aria-label={t('profiles.list')}>
          {profiles.map((p) => (
            <Button
              key={p.id}
              className={styles.item}
              appearance={selectedId === p.id ? 'secondary' : 'subtle'}
              onClick={() => {
                setSelectedId(p.id);
                setMessage(null);
              }}
            >
              {p.name}&nbsp;
              {p.builtin && (
                <Badge size="small" appearance="tint">
                  {t('profiles.builtin')}
                </Badge>
              )}
            </Button>
          ))}
          <Button icon={<AddRegular />} onClick={() => startNew()}>
            {t('profiles.new')}
          </Button>
          <Button icon={<ArrowUploadRegular />} onClick={() => fileRef.current?.click()}>
            {t('profiles.import')}
          </Button>
          <input
            ref={fileRef}
            type="file"
            accept=".yaml,.yml"
            hidden
            aria-label={t('profiles.import')}
            onChange={(e) => {
              const file = e.target.files?.[0];
              if (file) void importYaml(file);
              e.target.value = '';
            }}
          />
        </nav>

        {!draft ? (
          <span>{t('profiles.select')}</span>
        ) : (
          <div className={styles.editor}>
            {readOnly && (
              <MessageBar intent="info" layout="multiline">
                <MessageBarBody>{t('profiles.builtin_note')}</MessageBarBody>
              </MessageBar>
            )}
            <div className={styles.row}>
              {!readOnly && (
                <Button appearance="primary" icon={<SaveRegular />} onClick={() => void save()}>
                  {t('common.save')}
                </Button>
              )}
              <Button icon={<CopyRegular />} onClick={() => startNew(draft)}>
                {t('profiles.duplicate')}
              </Button>
              {current && (
                <Button icon={<ArrowDownloadRegular />} onClick={() => void exportYaml()}>
                  {t('profiles.export')}
                </Button>
              )}
              {current && !readOnly && (
                <Button icon={<DeleteRegular />} onClick={() => void remove()}>
                  {t('common.delete')}
                </Button>
              )}
            </div>

            <Field label={t('profiles.name')} required>
              <Input
                disabled={readOnly}
                value={draft.name}
                onChange={(_, d) => update({ name: d.value })}
              />
            </Field>
            <Field label={t('profiles.description')}>
              <Input
                disabled={readOnly}
                value={draft.description}
                onChange={(_, d) => update({ description: d.value })}
              />
            </Field>
            <div className={styles.row}>
              <Field label={t('profiles.language')}>
                <Dropdown
                  disabled={readOnly}
                  value={t(`profiles.lang_${draft.language}`)}
                  selectedOptions={[draft.language]}
                  onOptionSelect={(_, d) => update({ language: d.optionValue as 'pl' | 'en' })}
                >
                  <Option value="pl">{t('profiles.lang_pl')}</Option>
                  <Option value="en">{t('profiles.lang_en')}</Option>
                </Dropdown>
              </Field>
              <Field
                label={t('profiles.threshold', {
                  value: Math.round(draft.score_threshold * 100) + '%',
                })}
                style={{ minWidth: 280 }}
              >
                <Slider
                  disabled={readOnly}
                  min={0}
                  max={100}
                  step={5}
                  value={Math.round(draft.score_threshold * 100)}
                  onChange={(_, d) => update({ score_threshold: d.value / 100 })}
                />
              </Field>
            </div>

            <Subtitle2>{t('profiles.entities')}</Subtitle2>
            <Switch
              disabled={readOnly}
              label={t('profiles.entities_all')}
              checked={selectedEntities === null}
              onChange={(_, d) => update({ entities: d.checked ? null : [...entities] })}
            />
            {selectedEntities !== null && (
              <div className={styles.entities}>
                {entities.map((e) => (
                  <Checkbox
                    key={e}
                    disabled={readOnly}
                    label={entityLabel(t, e)}
                    checked={selectedEntities?.includes(e) ?? false}
                    onChange={(_, d) => toggleEntity(e, Boolean(d.checked))}
                  />
                ))}
              </div>
            )}
            <Field hint={t('profiles.special_categories_hint')}>
              <Switch
                disabled={readOnly}
                label={t('profiles.special_categories')}
                checked={draft.special_categories ?? true}
                onChange={(_, d) => update({ special_categories: Boolean(d.checked) })}
              />
            </Field>

            <Subtitle2>{t('profiles.default_operator')}</Subtitle2>
            <OperatorEditor
              disabled={readOnly}
              value={draft.default_operator}
              onChange={(v) => update({ default_operator: v })}
            />

            <Subtitle2>{t('profiles.per_entity')}</Subtitle2>
            {Object.entries(draft.operators).map(([entity, op]) => (
              <div key={entity} className={styles.rule}>
                <strong style={{ minWidth: 160 }}>{entityLabel(t, entity)}</strong>
                <OperatorEditor
                  disabled={readOnly}
                  value={op}
                  onChange={(v) => update({ operators: { ...draft.operators, [entity]: v } })}
                />
                {!readOnly && (
                  <Button
                    appearance="subtle"
                    icon={<DeleteRegular />}
                    aria-label={t('common.delete')}
                    onClick={() => {
                      const { [entity]: _removed, ...rest } = draft.operators;
                      update({ operators: rest });
                    }}
                  />
                )}
              </div>
            ))}
            {!readOnly && ruleEntities.length > 0 && (
              <Dropdown
                placeholder={t('profiles.add_rule')}
                selectedOptions={[]}
                value=""
                onOptionSelect={(_, d) =>
                  update({
                    operators: {
                      ...draft.operators,
                      [String(d.optionValue)]: { type: 'replace', params: {} },
                    },
                  })
                }
                style={{ maxWidth: 320 }}
              >
                {ruleEntities.map((e) => (
                  <Option key={e} value={e} text={entityLabel(t, e)}>
                    {entityLabel(t, e)}
                  </Option>
                ))}
              </Dropdown>
            )}

            <Field label={t('profiles.allow_list')}>
              <Textarea
                disabled={readOnly}
                value={draft.allow_list.join('\n')}
                onChange={(_, d) => update({ allow_list: lines(d.value) })}
              />
            </Field>
            <Checkbox
              disabled={readOnly}
              label={t('profiles.allow_regex')}
              checked={draft.allow_list_match === 'regex'}
              onChange={(_, d) => update({ allow_list_match: d.checked ? 'regex' : 'exact' })}
            />
            <Field label={t('profiles.deny_list')}>
              <Textarea
                disabled={readOnly}
                value={draft.deny_list.join('\n')}
                onChange={(_, d) => update({ deny_list: lines(d.value) })}
              />
            </Field>
            <Field label={t('profiles.context')}>
              <Textarea
                disabled={readOnly}
                value={draft.context.join('\n')}
                onChange={(_, d) => update({ context: lines(d.value) })}
              />
            </Field>
            <Switch
              disabled={readOnly}
              label={t('profiles.explain')}
              checked={draft.return_decision_process}
              onChange={(_, d) => update({ return_decision_process: Boolean(d.checked) })}
            />
          </div>
        )}
      </div>
    </section>
  );
}
