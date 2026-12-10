// Every value below is fake. Aadhaar and PAN values are generated so their checksums
// and formats pass validation; names and numbers belong to nobody.

import type { Action } from './types'

export interface Example {
  id: string
  label: string
  text: string
  /** What the default policy does with it. tests/e2e_check.py reads these to verify the demo. */
  expected: Action[]
}

export const EXAMPLES: Example[] = [
  {
    id: 'payments',
    label: 'Hinglish payment',
    text: 'Bhai Rohan Sharma ko 2500 bhej de, UPI rohan.sharma@okaxis hai. Uska PAN ABCPS1234K hai aur number 98765 43210, kal tak kar dena yaar.',
    expected: ['SANITIZE', 'BLOCK'],
  },
  {
    id: 'apikey',
    label: 'Code with API key',
    text: 'Why does this fail?\n\nimport openai\nclient = openai.OpenAI(api_key="sk-proj-9fKx2LmQ7vRt4ZpW8nYc3HdJ6sBa1EgU")\nresp = client.chat.completions.create(model="gpt-4o")',
    expected: ['BLOCK'],
  },
  {
    id: 'hr',
    label: 'HR message',
    text: "Hi team, please schedule the onboarding call for Priya Nair and Arjun Mehta at Infosys Pune. Priya's phone is +91 91234 56789, email priya.nair@example-hr.in.",
    expected: ['SANITIZE'],
  },
  {
    id: 'harmless',
    label: 'Harmless question',
    text: 'How do I make a fluffy masala omelette for two people? Keep it short.',
    expected: ['ALLOW'],
  },
  {
    id: 'password',
    label: 'Password in Hinglish',
    text: 'Server login nahi ho raha. Mera password Tiger@2024secure hai, username admin. Kya galat hai?',
    expected: ['PRIVATE_ROUTE'],
  },
  {
    id: 'order',
    label: 'Aadhaar look-alike',
    text: 'Mera order number 598259791904 hai, delivery abhi tak nahi aayi. Status check kar sakte ho?',
    expected: ['SANITIZE'],
  },
]

export const CHAT_SUGGESTIONS: string[] = [
  'Mera PAN ABCPS1234K hai, ITR filing ke liye kaunse documents chahiye?',
  'Draft a polite follow-up email to Priya Nair about the pending invoice.',
  'Mera password Tiger@2024secure hai, isko strong kaise banau?',
]
