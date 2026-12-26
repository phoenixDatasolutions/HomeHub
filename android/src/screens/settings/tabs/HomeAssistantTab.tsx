/**
 * Home Hub: everything for Home Assistant on one page. Two ways, and both are off until somebody switches them on:
 * MQTT, where this device appears in Home Assistant by itself, and the REST API for its integrations and commands.
 */
import React, { useCallback, useEffect, useState } from 'react';
import { Alert, Clipboard, NativeModules, StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { SettingsInfoBox, SettingsSection, SettingsSwitch } from '../../../components/settings';
import Icon from '../../../components/Icon';
import { MqttSettingsSection } from '../../../components/MqttSettingsSection';
import { Spacing, useTheme, useThemedStyles, type ThemeTokens } from '../../../theme';
import { httpServer } from '../../../utils/HttpServerModule';
import { ApiService } from '../../../utils/ApiService';

const Hub = NativeModules.HomeHub;

const HomeAssistantTab: React.FC = () => {
  const { Colors } = useTheme();
  const styles = useThemedStyles(makeStyles);
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [address, setAddress] = useState('');
  const [key, setKey] = useState('');

  const look = useCallback(async () => {
    const door: { open: boolean; port: number; key: string } = await Hub.door();
    setOpen(door.open);
    setKey(door.key);
    const { ip } = await httpServer.getServerInfo();
    setAddress(`http://${ip}:${door.port}`);
  }, []);
  useEffect(() => { look().catch(() => {}); }, [look]);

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
                Whoever has the key can change the screen, the sound and the page on this device, and look through the camera while the camera is switched on. Use it only in your home network.
              </Text>
            </SettingsInfoBox>
          </>
        )}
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
