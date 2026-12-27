/**
 * Home Hub inside FreeKiosk. The hub itself is a small server on this device (android/hub, homehub/ and the
 * Java files under io/github/phoenixdatasolutions/homehub). FreeKiosk shows its pages and does what it asks.
 */
import React, { useEffect, useState } from 'react';
import { DeviceEventEmitter, NativeModules, StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { WebView } from 'react-native-webview';
import { StorageService } from './utils/storage';
import { saveSecureApiKey } from './utils/secureStorage';
import { SETUP_DONE_KEY } from './utils/setupWizard';
import { askPermissions } from './utils/runtimePermissions';
import { ApiService } from './utils/ApiService';
import QrScannerModal from './components/QrScannerModal';

const Hub = NativeModules.HomeHub;
const START = '@homehub_start';

/** The group of settings a page of the hub asked for. KioskScreen takes it along when it opens them. */
let group: string | undefined;
export const askedGroup = (): string | undefined => { const g = group; group = undefined; return g; };

/** The address of the main hub, while this device is a screen of it. */
let main = '';

/** Is this a page of the hub on this device, or of the main hub it belongs to? */
export const isHubPage = (url: string | null | undefined): boolean =>
  /^http:\/\/127\.0\.0\.1:8090(\/|$)/.test(url ?? '') || (main !== '' && (url ?? '').startsWith(`${main}/`));
/** Back on the first page of the main hub opens the page of this device. There it can be its own hub again. */
export const ownPage = (url: string): boolean => {
  if (!main || !url.startsWith(`${main}/`)) return false;
  Hub.thisDevice();
  return true;
};
export const hubPath = (url: string): string => url.replace(/^http:\/\/[^/]+/, '').split(/[?#]/)[0] || '/';
export const hubHome = (url: string): string => `${url.split('/').slice(0, 3).join('/')}/`;

/** Once the hub runs: what FreeKiosk needs to know about it. Settings that somebody changed in FreeKiosk stay. */
async function prepare(): Promise<{ url: string; main: string; trouble: string }> {
  const hub: { url: string; start: string; main: string; trouble: string; port: number; key: string; follow?: boolean; light?: number } = await Hub.ready();
  const K = StorageService.KEYS;
  const before = await AsyncStorage.getItem(START);
  if (before === null) {
    await AsyncStorage.multiSet([
      [SETUP_DONE_KEY, 'true'], // the hub has a welcome page of its own
      [K.AUTO_BRIGHTNESS_ENABLED, JSON.stringify(hub.follow !== false)], // as it was in Home Hub 1.1.0
      [K.DEFAULT_BRIGHTNESS, JSON.stringify((hub.light ?? 60) / 100)],
      [K.AUTO_BRIGHTNESS_MIN, '0.1'],
      [K.AUTO_BRIGHTNESS_MAX, '1'],
      [K.SCREENSAVER_INACTIVITY_ENABLED, 'false'], // the photo frame stays on
      [K.PAUSE_WEB_MEDIA_WHEN_HIDDEN, 'false'], // music and alarms go on while the screen is dark
      [K.RETURN_MODE, 'button'], // not five quick taps anywhere: the pages have buttons to tap
      [K.INACTIVITY_RETURN_DELAY, '300'],
    ]);
  }
  main = hub.main;
  const first = main ? hub.start : hub.url + hub.start;
  if (before !== first) {
    // Another first page was chosen. After five minutes without a touch the photo frame or StandBy comes back.
    await StorageService.saveUrl(first);
    await AsyncStorage.multiSet([
      [K.INACTIVITY_RETURN_ENABLED, JSON.stringify(main !== '' || /^\/(frame|a\/standby)/.test(hub.start))],
      ...(main !== '' ? [[K.AUTO_RELOAD, 'true'] as [string, string]] : []), // the main hub may start later than this device
      [START, first],
    ]);
  }
  await saveSecureApiKey(hub.key);
  await StorageService.saveRestApiPort(hub.port);
  await StorageService.saveRestApiAllowControl(true);
  await StorageService.saveRestApiEnabled(true);
  return hub;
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
  const [photo, setPhoto] = useState(0);
  const [hub, setHub] = useState('');
  const [video, setVideo] = useState(false);
  const [lives, setLives] = useState(0);
  const [scan, setScan] = useState(false);
  const [lost, setLost] = useState('');

  const begin = () => {
    setState('starting');
    prepare().then((h) => { setHub(h.main ? '' : h.url); setLost(h.trouble); setState('ready'); }).catch((e) => setState(String(e?.message ?? 'The hub could not start.').replace(/^\w+Error: /, '')));
  };
  useEffect(() => {
    begin();
    const asked = DeviceEventEmitter.addListener('homehub', (e: { what: string; on: boolean; text?: string }) => {
      if (e.what === 'settings') group = e.text;
      if (e.what === 'photo') setPhoto(Date.now());
      if (e.what === 'camera') camera(e.on).catch(() => {});
      if (e.what === 'scan') setScan(true);
      if (e.what === 'role') begin(); // a screen of another hub now, or its own hub again, or the main hub has another address
      if (e.what === 'page') prepare().catch(() => {});
      if (e.what === 'main') setLost(e.text ?? '');
    });
    const looks = DeviceEventEmitter.addListener('onCameraStreamState', (e: { streaming: boolean }) => setSeen(e.streaming));
    return () => {
      asked.remove();
      looks.remove();
    };
  }, []);

  // Home Assistant took a photo: the sign stays for a few seconds
  useEffect(() => {
    if (!photo) return;
    const later = setTimeout(() => setPhoto(0), 6000);
    return () => clearTimeout(later);
  }, [photo]);

  if (state !== 'ready') {
    return (
      <View style={styles.wait}>
        <Text style={styles.say}>{state === 'starting' ? 'Starting your hub' : state}</Text>
        {state !== 'starting' && (
          <TouchableOpacity accessibilityRole="button" style={styles.again} onPress={begin}>
            <Text style={styles.againWord}>Try again</Text>
          </TouchableOpacity>
        )}
      </View>
    );
  }
  return (
    <View style={styles.all}>
      {children}
      {/* The music has a page of its own, so that a song goes on while the page in front changes. It stands next to the
          screen, and comes into view only for a video on the photo frame. It has to come after the kiosk's own WebView,
          because FreeKiosk takes the first one it finds. On a screen of another hub, the page of that hub plays by itself. */}
      {hub !== '' && <View style={[styles.player, video ? styles.inView : styles.aside]} pointerEvents={video ? 'auto' : 'none'} importantForAccessibility={video ? 'auto' : 'no-hide-descendants'}>
        <WebView
          key={lives}
          source={{ uri: `${hub}/web/speaker.html` }}
          style={styles.film}
          mediaPlaybackRequiresUserAction={false}
          allowsProtectedMedia
          setSupportMultipleWindows={false}
          onMessage={(e) => {
            try {
              const told = JSON.parse(e.nativeEvent.data);
              if ('view' in told) setVideo(told.view === true);
            } catch {}
          }}
          onRenderProcessGone={() => setLives((n) => n + 1)}
        />
      </View>}
      <QrScannerModal
        visible={scan}
        hint="Point the camera at the code on the main hub: Screens, then Add a screen"
        onClose={() => setScan(false)}
        onScanned={(code) => { setScan(false); Hub.scanned(code); }}
      />
      {lost !== '' && !seen && photo === 0 && (
        <View style={styles.sign}>
          <Text style={styles.words}>{lost}</Text>
          <TouchableOpacity accessibilityRole="button" style={styles.stop} onPress={() => Hub.thisDevice()}>
            <Text style={styles.stopWord}>This device</Text>
          </TouchableOpacity>
        </View>
      )}
      {(seen || photo > 0) && (
        <View style={styles.sign}>
          <Text style={styles.words}>{seen ? 'Somebody is looking through the camera of this device' : 'Home Assistant takes a photo with the camera of this device'}</Text>
          {seen && <TouchableOpacity accessibilityRole="button" style={styles.stop} onPress={() => Hub.cameraOff()}>
            <Text style={styles.stopWord}>Stop</Text>
          </TouchableOpacity>}
        </View>
      )}
    </View>
  );
};

const styles = StyleSheet.create({
  all: { flex: 1, overflow: 'hidden' },
  player: { position: 'absolute', width: 320, height: 200, overflow: 'hidden', backgroundColor: '#000000' },
  aside: { left: -340, top: 0 },
  inView: { right: 16, top: 16, borderRadius: 12 },
  film: { flex: 1, backgroundColor: '#000000' },
  wait: { flex: 1, alignItems: 'center', justifyContent: 'center', padding: 28, backgroundColor: '#070B16' },
  say: { fontSize: 21, textAlign: 'center', color: '#E9EFF9' },
  again: { marginTop: 24, borderRadius: 24, paddingVertical: 14, paddingHorizontal: 28, backgroundColor: '#1C5DD0' },
  againWord: { fontSize: 18, fontWeight: '600', color: '#FFFFFF' },
  sign: { position: 'absolute', left: 16, right: 16, bottom: 24, flexDirection: 'row', alignItems: 'center', gap: 12, borderRadius: 24, paddingVertical: 10, paddingLeft: 20, paddingRight: 10, backgroundColor: '#1C5DD0' },
  words: { flex: 1, fontSize: 16, color: '#FFFFFF' },
  stop: { borderRadius: 18, paddingVertical: 10, paddingHorizontal: 20, backgroundColor: '#FFFFFF' },
  stopWord: { fontSize: 16, fontWeight: '600', color: '#1C5DD0' },
});
