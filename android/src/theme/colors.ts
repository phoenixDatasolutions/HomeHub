/**
 * FreeKiosk v1.2 - Color Palette
 * Centralized color system for consistent UI.
 * Home Hub: the same colours as the pages of the hub (homehub/web/hub.css), so nothing changes between them.
 */

export const Colors = {
  // The one blue for everything that can be touched
  primary: '#1c5dd0',
  primaryLight: '#e3edfd',
  primaryDark: '#143f86',

  // Secondary accent
  secondary: '#0e7468',
  secondaryLight: '#dcf1ee',
  secondaryDark: '#0b5a51',

  // Status colors
  success: '#0e7468',
  successLight: '#dcf1ee',
  successDark: '#0b5a51',

  warning: '#9a5b00',
  warningLight: '#fdf1dc',
  warningDark: '#7a4700',

  error: '#b42a1d',
  errorLight: '#fde8e5',
  errorDark: '#93200f',

  info: '#1c5dd0',
  infoLight: '#e3edfd',
  infoDark: '#143f86',

  // Neutral colors (soft blue-tinted, echoing cloud light theme)
  background: '#e6edf8',
  surface: '#ffffff',
  surfaceVariant: '#f2f6fc',

  // Text colors (navy content, like cloud base-content)
  textPrimary: '#13203a',
  textSecondary: '#53627b',
  textHint: '#5f6e87',
  textDisabled: '#a9b4c6',
  textOnPrimary: '#ffffff',

  // Border colors (blue-tinted, subtle)
  border: '#b9c6da',
  borderLight: '#e6ebf3',
  divider: '#e6ebf3',

  // Specific UI elements
  switchTrackOff: '#b9c6da',
  switchTrackOn: '#1c5dd0',
  switchThumbOff: '#ffffff',

  // Shadows
  shadow: '#163052',

  // Tab specific
  tabActive: '#143f86',
  tabInactive: '#53627b',
  tabIndicator: '#1c5dd0',

  // Card backgrounds by type
  cardDefault: '#ffffff',
  cardInfo: '#e3edfd',
  cardWarning: '#fdf1dc',
  cardError: '#fde8e5',
  cardSuccess: '#dcf1ee',
};

export type ColorKey = keyof typeof Colors;
export type Palette = { [K in ColorKey]: string };

/**
 * Dark counterpart of Colors (Settings > General > Appearance, #164), key for key.
 * Same roles as the light palette: *Light are tinted backgrounds, *Dark the text and icons
 * drawn on them, so on a dark surface the *Light shades are dark and the *Dark shades light.
 * Home Hub: on the pale blue and the pale status colours of the dark theme, the text of a button is dark.
 * All values are #RRGGBB, as some components append an alpha byte to them.
 */
export const DarkColors: Palette = {
  primary: '#ffbd72',
  primaryLight: '#2b2a3d',
  primaryDark: '#ffe0b5',

  secondary: '#76d2c4',
  secondaryLight: '#15312f',
  secondaryDark: '#a4e6db',

  success: '#76d2c4',
  successLight: '#15312f',
  successDark: '#a4e6db',

  warning: '#f3c477',
  warningLight: '#352a16',
  warningDark: '#f8d8a3',

  error: '#ffb3a7',
  errorLight: '#3a201f',
  errorDark: '#ffcfc7',

  info: '#ffbd72',
  infoLight: '#2b2a3d',
  infoDark: '#ffe0b5',

  background: '#070b16',
  surface: '#151c30',
  surfaceVariant: '#0f1526',

  textPrimary: '#f1f5fd',
  textSecondary: '#bcc7da',
  textHint: '#a3afc6',
  textDisabled: '#56647c',
  textOnPrimary: '#2e1b00',

  border: '#4a5a76',
  borderLight: '#2a3249',
  divider: '#2a3249',

  switchTrackOff: '#4a5a76',
  switchTrackOn: '#ffbd72',
  switchThumbOff: '#ffffff',

  shadow: '#000000',

  tabActive: '#ffe0b5',
  tabInactive: '#bcc7da',
  tabIndicator: '#ffbd72',

  cardDefault: '#151c30',
  cardInfo: '#2b2a3d',
  cardWarning: '#352a16',
  cardError: '#3a201f',
  cardSuccess: '#15312f',
};

export default Colors;
