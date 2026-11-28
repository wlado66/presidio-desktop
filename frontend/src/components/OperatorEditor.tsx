import { Caption1, Checkbox, Dropdown, Field, Input, Option } from '@fluentui/react-components';
import { useTranslation } from 'react-i18next';
import { OPERATOR_TYPES, type OperatorConfig, type OperatorType } from '../api/client';

const DEFAULT_PARAMS: Record<OperatorType, OperatorConfig['params']> = {
  replace: {},
  redact: {},
  mask: { masking_char: '*', chars_to_mask: 100, from_end: false },
  hash: { hash_type: 'sha256' },
  encrypt: {},
  keep: {},
};

interface Props {
  value: OperatorConfig;
  onChange: (value: OperatorConfig) => void;
  disabled?: boolean;
  label?: string;
}

export function OperatorEditor({ value, onChange, disabled, label }: Props) {
  const { t } = useTranslation();
  const setParam = (key: string, v: string | number | boolean) =>
    onChange({ ...value, params: { ...value.params, [key]: v } });

  return (
    <div style={{ display: 'flex', flexWrap: 'wrap', gap: 12, alignItems: 'flex-end' }}>
      <Field label={label}>
        <Dropdown
          disabled={disabled}
          value={t(`operator.${value.type}`)}
          selectedOptions={[value.type]}
          onOptionSelect={(_, d) => {
            const type = d.optionValue as OperatorType;
            onChange({ type, params: { ...DEFAULT_PARAMS[type] } });
          }}
          style={{ minWidth: 220 }}
        >
          {OPERATOR_TYPES.map((op) => (
            <Option key={op} value={op}>
              {t(`operator.${op}`)}
            </Option>
          ))}
        </Dropdown>
      </Field>
      {value.type === 'replace' && (
        <Field label={t('operator.new_value')}>
          <Input
            disabled={disabled}
            value={String(value.params.new_value ?? '')}
            onChange={(_, d) => setParam('new_value', d.value)}
          />
        </Field>
      )}
      {value.type === 'mask' && (
        <>
          <Field label={t('operator.masking_char')}>
            <Input
              disabled={disabled}
              maxLength={1}
              style={{ width: 60 }}
              value={String(value.params.masking_char ?? '*')}
              onChange={(_, d) => setParam('masking_char', d.value || '*')}
            />
          </Field>
          <Field label={t('operator.chars_to_mask')}>
            <Input
              disabled={disabled}
              type="number"
              min={1}
              style={{ width: 90 }}
              value={String(value.params.chars_to_mask ?? 100)}
              onChange={(_, d) => setParam('chars_to_mask', Math.max(1, Number(d.value) || 1))}
            />
          </Field>
          <Checkbox
            disabled={disabled}
            label={t('operator.from_end')}
            checked={Boolean(value.params.from_end)}
            onChange={(_, d) => setParam('from_end', Boolean(d.checked))}
          />
        </>
      )}
      {value.type === 'hash' && (
        <Field label={t('operator.hash_type')}>
          <Dropdown
            disabled={disabled}
            value={String(value.params.hash_type ?? 'sha256').toUpperCase()}
            selectedOptions={[String(value.params.hash_type ?? 'sha256')]}
            onOptionSelect={(_, d) => setParam('hash_type', String(d.optionValue))}
            style={{ minWidth: 120 }}
          >
            <Option value="sha256">SHA256</Option>
            <Option value="sha512">SHA512</Option>
          </Dropdown>
        </Field>
      )}
      {value.type === 'encrypt' && <Caption1>{t('operator.encrypt_note')}</Caption1>}
    </div>
  );
}
