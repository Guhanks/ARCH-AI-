import { OrbitControls } from "@react-three/drei";
import { Canvas, type ThreeEvent, useThree } from "@react-three/fiber";
import { useEffect, useMemo, useRef, useState } from "react";
import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { useBlob } from "../api/hooks";
import type { Component } from "../api/types";
import { Loading, Problem } from "./ui";

export type Tint = "changed" | "removed" | "added";
const TINTS: Record<Tint, string> = { changed: "#d98a00", removed: "#c2352a", added: "#1f7a4d" };

interface Props {
  modelId: string;
  components: Component[];
  hidden?: Set<string>;
  selected?: string | null;
  onSelect?: (id: string | null) => void;
  tints?: Record<string, Tint>;
  colors?: Record<string, string>;
  front?: number | null;
  className?: string;
}

/** Shows the stored GLB itself, so what is on screen is what was validated. */
export function ModelViewer({ className = "h-[640px]", ...p }: Props) {
  const { data, error } = useBlob(`/models/${p.modelId}/glb`);
  const [scene, setScene] = useState<THREE.Group | null>(null);
  const [broken, setBroken] = useState<Error | null>(null);
  useEffect(() => {
    let live = true;
    setScene(null);
    if (!data) return;
    data.arrayBuffer().then((b) => new GLTFLoader().parseAsync(b, "")).then((g) => live && setScene(g.scene)).catch((e) => live && setBroken(e as Error));
    return () => { live = false; };
  }, [data]);
  return (
    <div className={`relative overflow-hidden rounded-md border border-line bg-[#dfe7ec] ${className}`}>
      {(error || broken) && <div className="p-4"><Problem error={error ?? broken} /></div>}
      {!scene && !error && !broken && <div className="grid h-full place-items-center"><Loading>Loading the model</Loading></div>}
      {scene && (
        <Canvas shadows="percentage" dpr={[1, 2]} gl={{ preserveDrawingBuffer: true }} camera={{ fov: 35, near: 0.1, far: 2000 }} onPointerMissed={() => p.onSelect?.(null)} aria-label="3D model of the building">
          <Model scene={scene} {...p} />
        </Canvas>
      )}
    </div>
  );
}

/** The component a mesh belongs to: names in the file are component IDs. */
function owner(o: THREE.Object3D | null, known: Set<string>): string | null {
  for (; o; o = o.parent) {
    const id = (o.userData.component_id as string | undefined) ?? o.userData.name ?? o.name;
    if (known.has(id)) return id;
  }
  return null;
}

function Model({ scene, components, hidden, selected, onSelect, tints, colors, front }: Omit<Props, "className"> & { scene: THREE.Group }) {
  const { camera, controls, size } = useThree() as unknown as { camera: THREE.PerspectiveCamera; controls: { target: THREE.Vector3; update: () => void } | null; size: { width: number; height: number } };
  const narrow = useRef(Math.max(1, 1.35 / (size.width / size.height))).current; // the first shape: resizing keeps the view
  const known = useMemo(() => new Set(components.map((c) => c.component_id)), [components]);
  const material = useMemo(() => new Map(components.map((c) => [c.component_id, c.material_id])), [components]);
  const originals = useRef(new Map<THREE.Mesh, THREE.MeshStandardMaterial>());
  // The first view is about the house, not about the road in front of it.
  const box = useMemo(() => {
    const around = new Set(components.filter((c) => c.floor_id == null).map((c) => c.component_id));
    const house = new THREE.Box3();
    scene.updateMatrixWorld(true);
    scene.traverse((o) => { if (o instanceof THREE.Mesh && !around.has(owner(o, known) ?? "")) house.expandByObject(o); });
    return house.isEmpty() ? new THREE.Box3().setFromObject(scene) : house;
  }, [scene, components, known]);
  const [center, reach] = useMemo(() => [box.getCenter(new THREE.Vector3()), box.getSize(new THREE.Vector3()).length()], [box]);

  useEffect(() => {
    originals.current.clear();
    scene.traverse((o) => {
      if (!(o instanceof THREE.Mesh)) return;
      o.castShadow = o.receiveShadow = true;
      originals.current.set(o, o.material as THREE.MeshStandardMaterial);
    });
  }, [scene]);

  useEffect(() => {
    const made: THREE.Material[] = [];
    for (const [mesh, base] of originals.current) {
      const id = owner(mesh, known);
      mesh.visible = !(id && hidden?.has(id));
      const tint = id && tints?.[id];
      const color = id && colors?.[material.get(id)!];
      if (!tint && !color && id !== selected) {
        mesh.material = base;
        continue;
      }
      const m = base.clone();
      if (color) m.color.set(color);
      if (tint) { m.color.set(TINTS[tint]); m.map = null; }
      if (id === selected) { m.color.lerp(new THREE.Color("#1b74ad"), 0.8); m.emissive.set("#1b74ad"); m.emissiveIntensity = 0.12; m.emissiveMap = null; }
      made.push(m);
      mesh.material = m;
    }
    return () => made.forEach((m) => m.dispose());
  }, [scene, known, material, hidden, selected, tints, colors]);

  useEffect(() => {
    // Plan (x, y) is (x, -z) in the file. Start in front of the building, a little to the right.
    const a = ((front ?? 270) * Math.PI) / 180 + 0.55;
    const d = reach * 1.2 * narrow;
    camera.position.set(center.x + Math.cos(a) * d, center.y + reach * 0.42 * narrow, center.z - Math.sin(a) * d);
    camera.lookAt(center);
    if (controls) { controls.target.copy(center); controls.update(); }
  }, [camera, controls, center, reach, front, narrow]);

  const target = useMemo(() => new THREE.Object3D(), []);
  const pick = (e: ThreeEvent<MouseEvent>) => {
    if (e.delta > 4 || !onSelect) return;
    const hit = e.intersections.find((i) => i.object.visible);
    e.stopPropagation();
    onSelect(hit ? owner(hit.object, known) : null);
  };
  return (
    <>
      <hemisphereLight args={["#ffffff", "#a9b0a6", 1.5]} />
      <directionalLight position={[center.x + reach * 0.5, reach * 1.1, center.z + reach * 0.75]} target={target} intensity={2.4} castShadow
        shadow-mapSize={[2048, 2048]} shadow-bias={-0.0004} shadow-normalBias={0.03}
        shadow-camera-left={-reach} shadow-camera-right={reach} shadow-camera-top={reach} shadow-camera-bottom={-reach} shadow-camera-far={reach * 4} />
      <primitive object={target} position={center} />
      <primitive object={scene} onClick={pick} />
      <mesh rotation-x={-Math.PI / 2} position={[center.x, box.min.y - 0.01, center.z]} receiveShadow>
        <circleGeometry args={[reach * 3, 64]} />
        <meshStandardMaterial color="#cfd8dc" roughness={1} />
      </mesh>
      <OrbitControls makeDefault maxPolarAngle={Math.PI / 2 - 0.02} minDistance={2} maxDistance={reach * 5} />
    </>
  );
}
