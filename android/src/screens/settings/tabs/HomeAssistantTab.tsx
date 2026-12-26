/**
 * Home Hub: everything for Home Assistant on one page. Two ways, and both are off until somebody switches them on:
 * MQTT, where this device appears in Home Assistant by itself, and the REST API for its integrations and commands.
 */
import React, { useCallback, useEffect, useState } from 'react';
import { Alert, Clipboard, NativeModules, StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { useTranslation } from 'react-i18next';
import { SettingsInfoBox, SettingsInput, SettingsSection, SettingsSwitch } from '../../../components/settings';
import Icon from '../../../components/Icon';
import { MqttSettingsSection } from '../../../components/MqttSettingsSection';
import { Spacing, useTheme, useThemedStyles, type ThemeTokens } from '../../../theme';
import { httpServer } from '../../../utils/HttpServerModule';
import { ApiService } from '../../../utils/ApiService';
import { StorageService } from '../../../utils/storage';

const Hub = NativeModules.HomeHub;

/** The camera as Home Assistant gets it: name of the text, how it is kept, and which numbers it takes. */
const NUMBERS: { name: string; read: () => Promise<number>; save: (n: number) => Promise<void>; takes: (n: number) => boolean }[] = [
  { name: 'cameraRotation', read: StorageService.getCameraStreamRotate, save: StorageService.saveCameraStreamRotate, takes: (n) => [-1, 0, 90, 180, 270].includes(n) },
  { name: 'streamFps', read: StorageService.getCameraStreamFps, save: StorageService.saveCameraStreamFps, takes: (n) => n >= 1 && n <= 30 },
  { name: 'streamQuality', read: StorageService.getCameraStreamQuality, save: StorageService.saveCameraStreamQuality, takes: (n) => n >= 1 && n <= 100 },
  { name: 'streamWidth', read: StorageService.getCameraStreamWidth, save: StorageService.saveCameraStreamWidth, takes: (n) => n >= 160 && n <= 3840 },
];

const HomeAssistantTab: React.FC = () => {
  const { t } = useTranslation();
  const { Colors } = useTheme();
  const styles = useThemedStyles(makeStyles);
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [address, setAddress] = useState('');
  const [key, setKey] = useState('');
  const [numbers, setNumbers] = useState<Record<string, string>>({});
  const [back, setBack] = useState(false);

  const look = useCallback(async () => {
    const door: { open: boolean; port: number; key: string } = await Hub.door();
    setOpen(door.open);
    setKey(door.key);
    const { ip } = await httpServer.getServerInfo();
    setAddress(`http://${ip}:${door.port}`);
  }, []);
  useEffect(() => { look().catch(() => {}); }, [look]);
  useEffect(() => {
    (async () => {
      const all: Record<string, string> = {};
      for (const n of NUMBERS) all[n.name] = String(await n.read());
      setNumbers(all);
      setBack((await StorageService.getCameraStreamCamera()) === 'back');
    })().catch(() => {});
  }, []);

  const type = async (n: (typeof NUMBERS)[number], text: string) => {
    setNumbers((all) => ({ ...all, [n.name]: text }));
    if (!/^-?\d+$/.test(text) || !n.takes(Number(text))) return;
    await n.save(Number(text));
    await ApiService.pushCameraStreamSettings();
  };

  const change = async (on: boolean) => {
    setBusy(true);
    setOpen(on);
    try {
      await Hub.setDoor(on);
      await httpServer.stopServer().catch(() => {});
      await ApiService.autoStart(); // listens again, now for this device only or for the home network
      await look();
    } catch (e: any) {
      Alert.alert('Home Assistant', e?.message ?? 'This did not work.');
      await look().catch(() => {});
    } finally {
      setBusy(false);
    }
  };

  const row = (label: string, value: string) => (
    <TouchableOpacity accessibilityRole="button" accessibilityLabel={`Copy: ${label}`} style={styles.row} onPress={() => { Clipboard.setString(value); Alert.alert('Copied', label); }}>
      <View style={styles.words}>
        <Text style={styles.label}>{label}</Text>
        <Text style={styles.value}>{value}</Text>
      </View>
      <Icon name="content-copy" size={20} color={Colors.primary} />
    </TouchableOpacity>
  );

  return (
    <View>
      <MqttSettingsSection />
      <SettingsSection title="REST API" icon="api">
        <SettingsSwitch
          label="Let Home Assistant in"
          hint="For integrations and commands that ask this device directly. Only with the key below."
          value={open}
          disabled={busy}
          onValueChange={change}
        />
        {open && (
          <>
            {row('Address', address)}
            {row('Key (X-Api-Key)', key)}
            <SettingsInfoBox variant="info">
              <Text style={styles.note}>
                Whoever has the key can change the screen, the sound and the page on this device, and take photos with its camera, also while the camera is switched off in Home Hub. The live picture works only while it is switched on. Use this only in your home network.
              </Text>
            </SettingsInfoBox>
          </>
        )}
      </SettingsSection>
      <SettingsSection title="Camera for Home Assistant" icon="camera">
        <SettingsSwitch
          label={t('components.apiSettings.streamBackCamera')}
          hint={t('components.apiSettings.streamBackCameraHint')}
          value={back}
          onValueChange={async (on) => {
            setBack(on);
            await StorageService.saveCameraStreamCamera(on ? 'back' : 'front');
            await ApiService.pushCameraStreamSettings();
          }}
        />
        {NUMBERS.map((n) => (
          <SettingsInput
            key={n.name}
            label={t(`components.apiSettings.${n.name}` as any)}
            hint={t(`components.apiSettings.${n.name}Hint` as any)}
            value={numbers[n.name] ?? ''}
            keyboardType="numeric"
            onChangeText={(text) => { type(n, text).catch(() => {}); }}
          />
        ))}
      </SettingsSection>
    </View>
  );
};

const makeStyles = ({ Colors, Typography }: ThemeTokens) => StyleSheet.create({
  row: { flexDirection: 'row', alignItems: 'center', gap: Spacing.md, minHeight: 56, paddingVertical: Spacing.sm, borderTopWidth: 1, borderTopColor: Colors.divider },
  words: { flex: 1 },
  label: { ...Typography.hint },
  value: { ...Typography.label },
  note: { ...Typography.body, color: Colors.infoDark },
});

export default HomeAssistantTab;
