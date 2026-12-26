/**
 * Home Hub inside FreeKiosk. The hub itself is a small server on this device (android/hub, homehub/ and the
 * Java files under io/github/phoenixdatasolutions/homehub). FreeKiosk shows its pages and does what it asks.
 */
import React, { useEffect, useState } from 'react';
import { DeviceEventEmitter, NativeModules, StyleSheet, Text, TouchableOpacity, useColorScheme, View } from 'react-native';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { StorageService } from './utils/storage';
import { saveSecureApiKey } from './utils/secureStorage';
import { SETUP_DONE_KEY } from './utils/setupWizard';
import { askPermissions } from './utils/runtimePermissions';
import { ApiService } from './utils/ApiService';

const Hub = NativeModules.HomeHub;
const START = '@homehub_start';

/** Is this a page of the hub on this device? */
export const isHubPage = (url: string | null | undefined): boolean => /^http:\/\/127\.0\.0\.1:809[01](\/|$)/.test(url ?? '');
export const hubPath = (url: string): string => url.replace(/^http:\/\/[^/]+/, '').split(/[?#]/)[0] || '/';
export const hubHome = (url: string): string => `${url.split('/').slice(0, 3).join('/')}/`;

/** Once the hub runs: what FreeKiosk needs to know about it. Settings that somebody changed in FreeKiosk stay. */
async function prepare(): Promise<void> {
  const hub: { url: string; start: string; port: number; key: string } = await Hub.ready();
  const K = StorageService.KEYS;
  const before = await AsyncStorage.getItem(START);
  if (before === null) {
    await AsyncStorage.multiSet([
      [SETUP_DONE_KEY, 'true'], // the hub has a welcome page of its own
      [K.AUTO_BRIGHTNESS_ENABLED, 'true'],
      [K.AUTO_BRIGHTNESS_MIN, '0.1'],
      [K.AUTO_BRIGHTNESS_MAX, '1'],
      [K.SCREENSAVER_INACTIVITY_ENABLED, 'false'], // the photo frame stays on
      [K.PAUSE_WEB_MEDIA_WHEN_HIDDEN, 'false'], // music and alarms go on while the screen is dark
      [K.RETURN_MODE, 'button'], // not five quick taps anywhere: the pages have buttons to tap
      [K.INACTIVITY_RETURN_DELAY, '300'],
    ]);
  }
  if (before !== hub.start) {
    // Another first page was chosen. After five minutes without a touch the photo frame or StandBy comes back.
    await StorageService.saveUrl(hub.url + hub.start);
    await AsyncStorage.multiSet([
      [K.INACTIVITY_RETURN_ENABLED, JSON.stringify(/^\/(frame|a\/standby)/.test(hub.start))],
      [START, hub.start],
    ]);
  }
  await saveSecureApiKey(hub.key);
  await StorageService.saveRestApiPort(hub.port);
  await StorageService.saveRestApiAllowControl(true);
  await StorageService.saveRestApiEnabled(true);
}

async function camera(on: boolean): Promise<void> {
  if (on) await askPermissions('camera');
  await StorageService.saveCameraStreamEnabled(on);
  await ApiService.pushCameraStreamSettings();
}

/** Waits for the hub before FreeKiosk opens its page, and shows a sign while somebody looks through the camera. */
export const HomeHub: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [state, setState] = useState<'starting' | 'ready' | string>('starting');
  const [seen, setSeen] = useState(false);
  const dark = useColorScheme() === 'dark';

  useEffect(() => {
    prepare().then(() => setState('ready')).catch((e) => setState(`The hub could not start. ${e?.message ?? ''}`));
    const asked = DeviceEventEmitter.addListener('homehub', (e: { what: string; on: boolean }) => {
      if (e.what === 'camera') camera(e.on).catch(() => {});
    });
    const looks = DeviceEventEmitter.addListener('onCameraStreamState', (e: { streaming: boolean }) => setSeen(e.streaming));
    return () => {
      asked.remove();
      looks.remove();
    };
  }, []);

  if (state !== 'ready') {
    return (
      <View style={[styles.wait, dark && styles.night]}>
        <Text style={[styles.say, dark && styles.pale]}>{state === 'starting' ? 'Starting your hub' : state}</Text>
      </View>
    );
  }
  return (
    <View style={styles.all}>
      {children}
      {seen && (
        <View style={styles.sign}>
          <Text style={styles.words}>Somebody is looking through the camera of this device</Text>
          <TouchableOpacity accessibilityRole="button" style={styles.stop} onPress={() => Hub.cameraOff()}>
            <Text style={styles.stopWord}>Stop</Text>
          </TouchableOpacity>
        </View>
      )}
    </View>
  );
};

const styles = StyleSheet.create({
  all: { flex: 1 },
  wait: { flex: 1, alignItems: 'center', justifyContent: 'center', padding: 28, backgroundColor: '#F2F6FC' },
  night: { backgroundColor: '#0A111E' },
  say: { fontSize: 21, textAlign: 'center', color: '#13203A' },
  pale: { color: '#E9EFF9' },
  sign: { position: 'absolute', left: 16, right: 16, bottom: 24, flexDirection: 'row', alignItems: 'center', gap: 12, borderRadius: 24, paddingVertical: 10, paddingLeft: 20, paddingRight: 10, backgroundColor: '#1C5DD0' },
  words: { flex: 1, fontSize: 16, color: '#FFFFFF' },
  stop: { borderRadius: 18, paddingVertical: 10, paddingHorizontal: 20, backgroundColor: '#FFFFFF' },
  stopWord: { fontSize: 16, fontWeight: '600', color: '#1C5DD0' },
});
