declare module "@oopz/admin-host" {
  import type React from "react";

  export type StatusKind = "neutral" | "success" | "warning" | "error";

  export interface AppContextValue {
    setStatus: (text: string, kind?: StatusKind) => void;
    toast: (text: string, kind?: "info" | "success" | "warning" | "error") => void;
    confirm: (title: string, message: string, opts?: { okText?: string; danger?: boolean }) => Promise<boolean>;
    navigate: (key: string) => void;
    refreshPluginNav: () => Promise<void>;
  }

  export function useApp(): AppContextValue;
  export function apiReq<T = Record<string, unknown>>(url: string, options?: RequestInit): Promise<T>;
  export function apiUpload<T = Record<string, unknown>>(url: string, formData: FormData): Promise<T>;
  export function adminUrl(path: string): string;
  export function copyText(value: string): Promise<void>;
  export function formatDuration(seconds: number): string;
  export function errorMessage(err: unknown, fallback?: string): string;

  export const AnimatedNumber: React.ComponentType<{ value: number; className?: string }>;
  export const EdButton: React.ComponentType<
    React.ButtonHTMLAttributes<HTMLButtonElement> & {
      variant?: "default" | "primary" | "ghost" | "danger";
      size?: "sm" | "md";
    }
  >;
  export const ToggleSwitch: React.ComponentType<{
    checked: boolean;
    onChange: (value: boolean) => void;
    disabled?: boolean;
  }>;
  export const EditorialSelect: React.ComponentType<{
    value: string;
    onChange: (value: string) => void;
    options: { value: string; label: string }[];
  }>;
  export const SlideSheet: React.ComponentType<{
    open: boolean;
    wide?: boolean;
    title: string;
    onClose: () => void;
    footer?: React.ReactNode;
    children?: React.ReactNode;
  }>;
  export const HelpTip: React.ComponentType<{ text: string; label?: string }>;
}

declare module "framer-motion" {
  import type React from "react";

  export const motion: Record<string, React.ComponentType<Record<string, unknown>>>;
  export const AnimatePresence: React.ComponentType<{ children?: React.ReactNode; mode?: string }>;
}
