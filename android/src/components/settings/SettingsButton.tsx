/**
 * FreeKiosk v1.2 - SettingsButton Component
 * Styled buttons for actions
 */

import React from 'react';
import { TouchableOpacity, Text, StyleSheet, ViewStyle, ActivityIndicator, View } from 'react-native';
import { Spacing, useTheme, useThemedStyles, type ThemeTokens } from '../../theme';
import Icon, { IconName } from '../Icon';

interface SettingsButtonProps {
  title: string;
  icon?: IconName;
  onPress: () => void;
  variant?: 'primary' | 'secondary' | 'success' | 'warning' | 'danger' | 'outline';
  size?: 'small' | 'medium' | 'large';
  disabled?: boolean;
  loading?: boolean;
  style?: ViewStyle;
  fullWidth?: boolean;
  /** Android TV: take the focus when the button appears, so the remote's OK has something to press. */
  hasTVPreferredFocus?: boolean;
}

const SettingsButton: React.FC<SettingsButtonProps> = ({
  title,
  icon,
  onPress,
  variant = 'primary',
  size = 'medium',
  disabled = false,
  loading = false,
  style,
  fullWidth = true,
  hasTVPreferredFocus = false,
}) => {
  const { Colors } = useTheme();
  const styles = useThemedStyles(makeStyles);
  // Home Hub: the one important button is blue, the others are quiet, as on the pages of the hub
  const getBackgroundColor = () => {
    if (disabled) return Colors.borderLight;
    switch (variant) {
      case 'secondary':
      case 'outline': return Colors.primaryLight;
      case 'warning': return Colors.warningLight;
      case 'danger': return Colors.errorLight;
      default: return Colors.primary;
    }
  };

  const getTextColor = () => {
    if (disabled) return Colors.textHint;
    switch (variant) {
      case 'secondary':
      case 'outline': return Colors.primaryDark;
      case 'warning': return Colors.warningDark;
      case 'danger': return Colors.errorDark;
      default: return Colors.textOnPrimary;
    }
  };

  const getPadding = () => {
    switch (size) {
      case 'small': return { paddingVertical: 8, paddingHorizontal: 12 };
      case 'large': return { paddingVertical: 15, paddingHorizontal: 24 };
      default: return { paddingVertical: 12, paddingHorizontal: 20 };
    }
  };

  const getFontSize = () => {
    switch (size) {
      case 'small': return 14;
      case 'large': return 18;
      default: return 16;
    }
  };

  return (
    <TouchableOpacity
      style={[
        styles.button,
        {
          backgroundColor: getBackgroundColor(),
          ...getPadding(),
        },
        fullWidth && styles.fullWidth,
        style,
      ]}
      onPress={onPress}
      disabled={disabled || loading}
      activeOpacity={0.8}
      hasTVPreferredFocus={hasTVPreferredFocus}
    >
      {loading ? (
        <ActivityIndicator color={getTextColor()} size="small" />
      ) : (
        <View style={styles.content}>
          {icon && <Icon name={icon} size={getFontSize()} color={getTextColor()} style={styles.icon} />}
          <Text style={[styles.text, { color: getTextColor(), fontSize: getFontSize() }]}>
            {title}
          </Text>
        </View>
      )}
    </TouchableOpacity>
  );
};

const makeStyles = (_: ThemeTokens) => StyleSheet.create({
  button: {
    borderRadius: Spacing.buttonRadius,
    minHeight: 48,
    alignItems: 'center',
    justifyContent: 'center',
    marginTop: Spacing.sm,
  },
  fullWidth: {
    width: '100%',
  },
  content: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
  },
  icon: {
    marginRight: 8,
  },
  text: {
    fontWeight: '600',
    textAlign: 'center',
  },
});

export default SettingsButton;
