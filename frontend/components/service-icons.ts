import { CarFront, Fingerprint, HeartPulse, Landmark, MapPinned, UserRound, type LucideIcon } from "lucide-react";

const SERVICE_ICONS: Record<string, LucideIcon> = {
  epassport: Fingerprint,
  birth_registration: UserRound,
  nid: Landmark,
  driving_licence: CarFront,
  death_registration: HeartPulse,
  land_mutation: MapPinned,
};

/** One colour per service, so it can be recognised on every page. Red and amber stay for warnings. */
const SERVICE_TONES: Record<string, string> = {
  epassport: "bg-emerald-100 text-emerald-800",
  birth_registration: "bg-fuchsia-100 text-fuchsia-900",
  nid: "bg-sky-100 text-sky-900",
  driving_licence: "bg-indigo-100 text-indigo-900",
  death_registration: "bg-slate-200 text-slate-800",
  land_mutation: "bg-lime-100 text-lime-900",
};

export function serviceIcon(serviceId: string): LucideIcon {
  return SERVICE_ICONS[serviceId] ?? Landmark;
}

export function serviceTone(serviceId: string): string {
  return SERVICE_TONES[serviceId] ?? SERVICE_TONES.epassport;
}
