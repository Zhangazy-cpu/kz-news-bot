import React, {useEffect, useState} from 'react';
import {AbsoluteFill, Audio, Img, Sequence, continueRender, delayRender, interpolate, staticFile, useCurrentFrame} from 'remotion';
import {ReelProps} from './types';
import {BODY_FONT, C, FPS, TITLE_FONT, isLightBg} from './theme';
import {Background} from './components/Backgrounds';
import {SceneView} from './components/Scenes';
import {Subtitles} from './components/Subtitles';

const AUTO_BG = ['dark', 'light', 'waves', 'marble', 'blobs'] as const;

const Header: React.FC<{handle: string; brand: string; light: boolean}> = ({handle, brand, light}) => (
  <div style={{position: 'absolute', top: 120, left: 90, display: 'flex', alignItems: 'center', gap: 16}}>
    <div
      style={{
        width: 58,
        height: 58,
        borderRadius: 29,
        background: `linear-gradient(135deg, ${C.accent}, ${C.hot})`,
        color: C.white,
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        fontFamily: TITLE_FONT,
        fontWeight: 800,
        fontSize: 24,
        border: '3px solid rgba(255,255,255,0.8)',
      }}
    >
      {brand}
    </div>
    <div style={{fontFamily: BODY_FONT, fontWeight: 700, fontSize: 30, color: light ? C.ink : C.white, opacity: 0.9}}>{handle}</div>
  </div>
);

const SceneWrap: React.FC<{children: React.ReactNode; dur: number}> = ({children, dur}) => {
  const f = useCurrentFrame();
  const inP = interpolate(f, [0, 7], [0, 1], {extrapolateRight: 'clamp'});
  const outP = interpolate(f, [dur - 5, dur], [1, 0], {extrapolateLeft: 'clamp'});
  const p = Math.min(inP, outP);
  return (
    <AbsoluteFill style={{opacity: p, transform: `scale(${1.03 - 0.03 * inP})`, filter: `blur(${(1 - p) * 12}px)`}}>
      {children}
    </AbsoluteFill>
  );
};

const PhotoBg: React.FC<{src: string; pos?: string; credit?: string}> = ({src, pos, credit}) => {
  const f = useCurrentFrame();
  const zoom = 1.08 + f / 3000;
  return (
    <AbsoluteFill style={{background: C.dark, overflow: 'hidden'}}>
      <Img src={staticFile(src)} style={{width: '100%', height: '100%', objectFit: 'cover', objectPosition: pos ?? '50% 50%', transform: `scale(${zoom})`, filter: 'blur(2px) saturate(1.1)'}} />
      <AbsoluteFill style={{background: 'linear-gradient(180deg, rgba(12,10,20,0.72) 0%, rgba(12,10,20,0.55) 40%, rgba(12,10,20,0.82) 75%, rgba(12,10,20,0.95) 100%)'}} />
      {credit ? (
        <div style={{position: 'absolute', top: 128, right: 90, fontFamily: BODY_FONT, fontWeight: 700, fontSize: 24, color: 'rgba(255,255,255,0.85)', background: 'rgba(0,0,0,0.35)', padding: '6px 14px', borderRadius: 12}}>{credit}</div>
      ) : null}
    </AbsoluteFill>
  );
};

export const totalFrames = (p: ReelProps) => p.scenes.reduce((a, s) => a + Math.max(1, Math.round(s.duration * FPS)), 0);

export const NewsReel: React.FC<ReelProps> = (props) => {
  const [handle] = useState(() => delayRender('fonts'));
  useEffect(() => {
    document.fonts.ready.then(() => continueRender(handle));
  }, [handle]);

  let from = 0;
  return (
    <AbsoluteFill style={{background: C.dark}}>
      {props.audio ? <Audio src={staticFile(props.audio)} /> : null}
      {props.scenes.map((s, i) => {
        const dur = Math.max(1, Math.round(s.duration * FPS));
        const bg = s.imageFull || s.bgPhoto ? 'dark' : s.bg ?? AUTO_BG[i % AUTO_BG.length];
        const scene = {...s, bg};
        const seq = (
          <Sequence key={i} from={from} durationInFrames={dur}>
            {s.bgPhoto ? <PhotoBg src={s.bgPhoto} pos={s.bgPhotoPos} credit={s.credit} /> : <Background bg={bg} />}
            <SceneWrap dur={dur}>
              <SceneView scene={scene} handle={props.handle} source={props.source} />
            </SceneWrap>
            <Header handle={props.handle} brand={props.brand} light={isLightBg(bg)} />
            <Subtitles words={s.words} />
          </Sequence>
        );
        from += dur;
        return seq;
      })}
    </AbsoluteFill>
  );
};
