/**
 * Filter option constants for list pages
 * @module lib/constants/filters
 */

type Option = { value: string; label: string };

export const LEAD_STATUSES: Option[] = [
  { value: 'ALL', label: 'All Statuses' },
  { value: 'ASSIGNED', label: 'Assigned' },
  { value: 'IN_PROCESS', label: 'In Process' },
  { value: 'CONVERTED', label: 'Converted' },
  { value: 'RECYCLED', label: 'Recycled' },
  { value: 'CLOSED', label: 'Closed' }
];

export const LEAD_RATINGS: Option[] = [
  { value: 'ALL', label: 'All Ratings' },
  { value: 'HOT', label: 'Hot' },
  { value: 'WARM', label: 'Warm' },
  { value: 'COLD', label: 'Cold' }
];

export const CASE_STATUSES: Option[] = [
  { value: 'ALL', label: 'All Statuses' },
  { value: 'New', label: 'New' },
  { value: 'Assigned', label: 'Assigned' },
  { value: 'Pending', label: 'Pending' },
  { value: 'Closed', label: 'Closed' },
  { value: 'Rejected', label: 'Rejected' },
  { value: 'Duplicate', label: 'Duplicate' }
];

export const CASE_TYPES: Option[] = [
  { value: '', label: 'Select Type' },
  { value: 'Question', label: 'Question' },
  { value: 'Incident', label: 'Incident' },
  { value: 'Problem', label: 'Problem' }
];

export const PRIORITIES: Option[] = [
  { value: 'ALL', label: 'All Priorities' },
  { value: 'High', label: 'High' },
  { value: 'Medium', label: 'Medium' },
  { value: 'Low', label: 'Low' }
];

export const TASK_STATUSES: Option[] = [
  { value: 'ALL', label: 'All Statuses' },
  { value: 'New', label: 'New' },
  { value: 'In Progress', label: 'In Progress' },
  { value: 'Completed', label: 'Completed' }
];

export const OPPORTUNITY_TYPES: Option[] = [
  { value: '', label: 'Select Type' },
  { value: 'NEW_BUSINESS', label: 'New Business' },
  { value: 'EXISTING_BUSINESS', label: 'Existing Business' },
  { value: 'RENEWAL', label: 'Renewal' },
  { value: 'UPSELL', label: 'Upsell' },
  { value: 'CROSS_SELL', label: 'Cross-sell' }
];

export const CURRENCY_CODES: Option[] = [
  { value: '', label: 'Select Currency' },
  { value: 'USD', label: 'USD - Dollar' },
  { value: 'EUR', label: 'EUR - Euro' },
  { value: 'GBP', label: 'GBP - Pound' },
  { value: 'INR', label: 'INR - Rupee' },
  { value: 'CAD', label: 'CAD - Dollar' },
  { value: 'AUD', label: 'AUD - Dollar' },
  { value: 'JPY', label: 'JPY - Yen' },
  { value: 'CNY', label: 'CNY - Yuan' },
  { value: 'CHF', label: 'CHF - Franc' },
  { value: 'SGD', label: 'SGD - Dollar' },
  { value: 'AED', label: 'AED - Dirham' },
  { value: 'BRL', label: 'BRL - Real' },
  { value: 'MXN', label: 'MXN - Peso' },
  { value: 'ZAR', label: 'ZAR - Rand' },
  { value: 'QAR', label: 'QAR - Riyal' }
];

export const CURRENCY_SYMBOLS: Record<string, string> = {
  USD: '$',
  EUR: '€',
  GBP: '£',
  INR: '₹',
  CAD: 'CA$',
  AUD: 'A$',
  JPY: '¥',
  CNY: '¥',
  CHF: 'CHF',
  SGD: 'S$',
  AED: 'د.إ',
  BRL: 'R$',
  MXN: 'MX$',
  ZAR: 'R',
  QAR: 'QAR'
};
