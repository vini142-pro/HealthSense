import type { RedFlagMatch, RedFlagResult } from '../types/triage';

interface OfflineRule {
  rule_id: string;
  category: string;
  description: string;
  action: string;
  patterns: RegExp[];
}

const NEGATION_PREFIXES = ['no ', 'not ', 'without ', 'denies ', 'nahi '];

const OFFLINE_RED_FLAG_RULES: OfflineRule[] = [
  {
    rule_id: 'RF_CHEST_PAIN',
    category: 'cardiac',
    description: 'Chest pain, pressure, tightness, or pain radiating to arm/jaw',
    action: 'Call emergency services immediately and rest while waiting for help.',
    patterns: [
      /\bchest pain\b/i,
      /\bchest tightness\b/i,
      /\bseene mein (?:[a-z]+ ){0,2}dard\b/i,
      /\bchhati mein (?:[a-z]+ ){0,2}dard\b/i,
    ],
  },
  {
    rule_id: 'RF_SEVERE_BREATHING',
    category: 'respiratory',
    description: 'Severe difficulty breathing or blue lips',
    action: 'Seek immediate emergency care; sit upright if comfortable.',
    patterns: [/\bcan'?t breathe\b/i, /\bcannot breathe\b/i, /\bdifficulty breathing\b/i, /\bblue lips\b/i, /\bsaans phoolna\b/i],
  },
  {
    rule_id: 'RF_FAINTING',
    category: 'neurological_circulatory',
    description: 'Fainting or loss of consciousness',
    action: 'Call emergency services immediately.',
    patterns: [/\bfainted\b/i, /\bpassed out\b/i, /\bunconscious\b/i, /\bbehosh\b/i],
  },
  {
    rule_id: 'RF_STROKE_SIGNS',
    category: 'stroke',
    description: 'Potential stroke signs (face drooping, slurred speech, one-sided weakness)',
    action: 'Call emergency services immediately — note the time symptoms started.',
    patterns: [/\bface droop/i, /\bslurred speech\b/i, /\bone side weakness\b/i, /\bsudden numbness\b/i],
  },
  {
    rule_id: 'RF_SEVERE_BLEEDING',
    category: 'trauma_hemorrhage',
    description: 'Severe bleeding or vomiting blood',
    action: 'Apply direct pressure if safe and call emergency services immediately.',
    patterns: [/\bsevere bleeding\b/i, /\bbleeding won'?t stop\b/i, /\bvomiting blood\b/i, /\bkhoon ki ulti\b/i],
  },
  {
    rule_id: 'RF_SUICIDAL_THOUGHTS',
    category: 'mental_health_crisis',
    description: 'Thoughts of self-harm or suicide',
    action: 'Call emergency services or a crisis helpline immediately.',
    patterns: [/\bsuicidal\b/i, /\bkill myself\b/i, /\bhurt myself\b/i, /\bself[- ]harm\b/i],
  },
];

function isNegated(text: string, matchIndex: number): boolean {
  const window = text.slice(Math.max(0, matchIndex - 24), matchIndex).toLowerCase();
  const clause = window.split(/[.,;!?]/).pop() ?? '';
  return NEGATION_PREFIXES.some((prefix) => clause.endsWith(prefix) || clause.includes(` ${prefix}`));
}

export function checkOfflineRedFlags(
  rawText: string,
  emergencyNumber: string,
): RedFlagResult {
  const lowered = rawText.toLowerCase();
  const matched: RedFlagMatch[] = [];

  for (const rule of OFFLINE_RED_FLAG_RULES) {
    for (const pattern of rule.patterns) {
      const match = pattern.exec(lowered);
      if (match && !isNegated(lowered, match.index)) {
        matched.push({
          rule_id: rule.rule_id,
          category: rule.category,
          description: rule.description,
          action: rule.action,
        });
        break;
      }
    }
  }

  const isEmergency = matched.length > 0;
  return {
    is_emergency: isEmergency,
    matched_rules: matched,
    message: isEmergency
      ? `Offline Red-Flag Alert: Call ${emergencyNumber} or go to the nearest emergency department immediately.`
      : 'Offline-Lite check: No immediate emergency red flags matched. Reconnect for full AI follow-up assessment.',
  };
}
