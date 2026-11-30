import {
  Camera,
  CloudSun,
  Code2,
  Image as ImageIcon,
  Mail,
  Sparkles,
  Table2,
  type LucideIcon,
} from 'lucide-react';
import type { AgentId } from '../types/domain';

export interface SpecializedAgentMeta {
  id: AgentId;
  number: string;
  name: string;
  shortName: string;
  description: string;
  access: 'public' | 'gated';
  icon: LucideIcon;
  requiresTools: boolean;
  requiresVision: boolean;
}

export const SPECIALIZED_AGENTS: SpecializedAgentMeta[] = [
  {
    id: 'general',
    number: '00',
    name: 'General Assistant',
    shortName: 'General',
    description: 'Cross-cutting hub assistant with Web Search, RAG & Voice',
    access: 'public',
    icon: Sparkles,
    requiresTools: false,
    requiresVision: false,
  },
  {
    id: 'weather',
    number: '01',
    name: 'Weather AI',
    shortName: 'Weather',
    description: 'Live forecast & climate advice using browser GPS',
    access: 'public',
    icon: CloudSun,
    requiresTools: true,
    requiresVision: false,
  },
  {
    id: 'email',
    number: '02',
    name: 'Email Report',
    shortName: 'Email Report',
    description: 'Draft & send spreadsheet KPI reports via email',
    access: 'gated',
    icon: Mail,
    requiresTools: true,
    requiresVision: false,
  },
  {
    id: 'sheets',
    number: '03',
    name: 'Google Sheets',
    shortName: 'Sheets',
    description: 'Read, analyze & edit private Google Sheets',
    access: 'gated',
    icon: Table2,
    requiresTools: true,
    requiresVision: false,
  },
  {
    id: 'food',
    number: '04',
    name: 'Food Photo Vision',
    shortName: 'Food Vision',
    description: 'Analyze meal photos with Vision AI for macros',
    access: 'public',
    icon: Camera,
    requiresTools: false,
    requiresVision: true,
  },
  {
    id: 'image',
    number: '05',
    name: 'Image Gen',
    shortName: 'Image Gen',
    description: 'Generate studio visuals via Multimodal Provider',
    access: 'public',
    icon: ImageIcon,
    requiresTools: false,
    requiresVision: false,
  },
  {
    id: 'coding',
    number: '09',
    name: 'Coding & Artifacts',
    shortName: 'Coding',
    description: 'Draft multi-file code & live HTML/React previews',
    access: 'public',
    icon: Code2,
    requiresTools: true,
    requiresVision: false,
  },
];

export function getAgentMeta(agentId: AgentId): SpecializedAgentMeta {
  return SPECIALIZED_AGENTS.find((agent) => agent.id === agentId) ?? SPECIALIZED_AGENTS[0];
}
