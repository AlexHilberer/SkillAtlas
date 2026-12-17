import type { Hint } from '../../api'
import { t } from '../../i18n'

const num = (h: Hint, key: string) => Number(h[key] ?? 0)

const REASONS: Record<string, (h: Hint) => string> = {
  term_many: h => t('Found in {n} ads, the model is {p}% sure.', { n: num(h, 'n'), p: num(h, 'p') }),
  term_few: h => t('Found in only {n} ads.', { n: num(h, 'n') }),
  term_mid: h => t('Found in {n} ads, the model is {p}% sure.', { n: num(h, 'n'), p: num(h, 'p') }),
  learned_few: h => t('Found in only {n} ad.', { n: num(h, 'n') }),
  learned_ok: h => t('Found in {n} ads.', { n: num(h, 'n') }),
  title_many_skills: h => t('Its jobs name {n} skills on average.', { n: num(h, 'n') }),
  title_few_skills: h => t('Its jobs name {n} skills on average.', { n: num(h, 'n') }),
  title_some_skills: h => t('Its jobs name {n} skills on average.', { n: num(h, 'n') }),
  title_unknown: () => t('No skills found in its jobs.'),
  level_years: h => t('The ad asks for {years} years, which fits {implied}.', { years: num(h, 'years'), implied: String(h.implied) }),
  level_default: () => t('No years stated, and mid-level is the model’s default guess.'),
  level_no_hint: () => t('No years stated.'),
  dup_same: h => t('Same company and title, {meaning}% same meaning.', { meaning: num(h, 'meaning') }),
  dup_different: h => t('Little in common: {text}% same wording.', { text: num(h, 'text') }),
  dup_unsure: h => t('{text}% same wording, not conclusive.', { text: num(h, 'text') }),
}

export const reason = (h: Hint) => REASONS[h.why]?.(h) ?? ''
