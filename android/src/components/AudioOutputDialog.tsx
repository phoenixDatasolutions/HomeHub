import React, { useCallback, useEffect, useState } from 'react';
import {
  ActivityIndicator,
  Modal,
  NativeModules,
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
} from 'react-native';
import Icon, { IconName } from './Icon';
import { DarkColors as Colors } from '../theme';
import { useTranslation } from 'react-i18next';

const { AudioControlModule } = NativeModules;

const OUTPUT_ICONS: Record<string, IconName> = {
  auto: 'volume-high',
  speaker: 'volume-high',
  speaker_forced: 'volume-high',
  wired_headphones: 'headphones',
  wired_headset: 'headphones',
  usb_headset: 'headphones',
  hdmi: 'television',
  bluetooth_a2dp: 'bluetooth',
  bluetooth_sco: 'microphone',
};

interface AudioOutput {
  id: string;
  label: string;
  type: string;
}

interface AudioInfo {
  isMuted: boolean;
  currentOutput: string;
  availableOutputs: AudioOutput[];
}

interface Props {
  visible: boolean;
  onClose: () => void;
}

export default function AudioOutputDialog({ visible, onClose }: Props) {
  const { t } = useTranslation();
  const [audioInfo, setAudioInfo] = useState<AudioInfo | null>(null);
  const [isLoading, setIsLoading] = useState(false);

  const refreshAudio = useCallback(async () => {
    if (!AudioControlModule) return;
    setIsLoading(true);
    try {
      const info: AudioInfo = await AudioControlModule.getAudioInfo();
      setAudioInfo(info);
    } catch (e) {
      console.warn('[AudioOutputDialog] getAudioInfo error:', e);
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    if (visible) refreshAudio();
  }, [visible, refreshAudio]);

  const handleSelectOutput = async (output: AudioOutput) => {
    try {
      await AudioControlModule.setAudioOutput(output.id);
      onClose();
    } catch (e) {
      console.warn('[AudioOutputDialog] setAudioOutput error:', e);
    }
  };

  const handleMuteToggle = async () => {
    if (!audioInfo) return;
    try {
      await AudioControlModule.setMuted(!audioInfo.isMuted);
      await refreshAudio();
    } catch (e) {
      console.warn('[AudioOutputDialog] setMuted error:', e);
    }
  };

  const outputs = audioInfo?.availableOutputs ?? [];

  return (
    <Modal
      visible={visible}
      transparent
      animationType="fade"
      onRequestClose={onClose}
    >
      <TouchableOpacity style={styles.overlay} activeOpacity={1} onPress={onClose}>
        <TouchableOpacity style={styles.card} activeOpacity={1}>
          <Text style={styles.title}>{t('components.audioOutputDialog.title')}</Text>

          {isLoading && !audioInfo ? (
            <ActivityIndicator color="#2b7fff" />
          ) : (
            <>
              {outputs.map((out) => {
                const isActive = out.type === audioInfo?.currentOutput || out.id === audioInfo?.currentOutput;
                return (
                  <TouchableOpacity
                    key={`${out.id}-${out.label}`}
                    style={[styles.row, isActive && styles.rowActive]}
                    onPress={() => handleSelectOutput(out)}
                  >
                    <View style={styles.rowIcon}>
                      <Icon name={OUTPUT_ICONS[out.type] ?? 'volume-high'} size={22} color={isActive ? Colors.primaryDark : Colors.textSecondary} />
                    </View>
                    <Text style={[styles.rowLabel, isActive && styles.rowLabelActive]}>{out.label}</Text>
                    {isActive && <Icon name="check" size={18} color={Colors.primary} />}
                  </TouchableOpacity>
                );
              })}

              {outputs.length === 0 && (
                <Text style={styles.empty}>{t('components.audioOutputDialog.noOutputsFound')}</Text>
              )}

              <TouchableOpacity style={styles.muteButton} onPress={handleMuteToggle}>
                <Icon name={audioInfo?.isMuted ? 'volume-off' : 'volume-high'} size={20} color="#fff" style={styles.muteIcon} />
                <Text style={styles.muteLabel}>{audioInfo?.isMuted ? t('components.audioOutputDialog.unmute') : t('components.audioOutputDialog.mute')}</Text>
              </TouchableOpacity>
            </>
          )}
        </TouchableOpacity>
      </TouchableOpacity>
    </Modal>
  );
}

const styles = StyleSheet.create({
  overlay: {
    flex: 1,
    backgroundColor: 'rgba(0,0,0,0.42)',
    justifyContent: 'center',
    alignItems: 'center',
    padding: 24,
  },
  card: {
    width: '100%',
    maxWidth: 360,
    backgroundColor: '#151c30',
    borderRadius: 16,
    padding: 16,
    elevation: 8,
  },
  title: {
    color: '#f1f5fd',
    fontSize: 18,
    fontWeight: '700',
    marginBottom: 12,
  },
  row: {
    minHeight: 52,
    flexDirection: 'row',
    alignItems: 'center',
    borderRadius: 12,
    paddingHorizontal: 12,
    marginBottom: 8,
    borderWidth: 1,
    borderColor: '#2a3249',
    backgroundColor: '#0f1526',
  },
  rowActive: {
    borderColor: '#ffbd72',
    backgroundColor: '#2b2a3d',
  },
  rowIcon: {
    width: 36,
    alignItems: 'flex-start',
    justifyContent: 'center',
  },
  rowLabel: {
    flex: 1,
    color: '#f1f5fd',
    fontSize: 15,
    fontWeight: '600',
  },
  rowLabelActive: {
    color: '#ffe0b5',
  },
  check: {
    color: '#ffbd72',
    fontSize: 18,
    fontWeight: '700',
  },
  empty: {
    color: '#bcc7da',
    fontSize: 14,
    paddingVertical: 12,
    textAlign: 'center',
  },
  muteButton: {
    minHeight: 48,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    borderRadius: 12,
    backgroundColor: '#1b2a4d',
    marginTop: 4,
    paddingHorizontal: 12,
  },
  muteIcon: {
    marginRight: 8,
  },
  muteLabel: {
    color: '#fff',
    fontSize: 15,
    fontWeight: '700',
  },
});
