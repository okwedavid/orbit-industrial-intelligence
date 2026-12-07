"use client";

import { Canvas, useFrame } from "@react-three/fiber";
import { ContactShadows, Html, OrbitControls } from "@react-three/drei";
import { useMemo, useRef, useState } from "react";
import * as THREE from "three";

export type TwinObject = {
  id: string;
  asset_id: string;
  name: string;
  asset_tag: string;
  status: string;
  x: number;
  z: number;
  rotation_y: number;
  width: number;
  height: number;
  depth: number;
  shape: string;
  open_anomalies: number;
  worst_severity: string | null;
  open_tasks: number;
  last_inspection: { decision: string; label: string | null; at: string } | null;
  line_name: string | null;
};

const COLOR = {
  operational: "#19B7A5",
  idle: "#718083",
  under_review: "#E5A93D",
  maintenance: "#E46D56",
  decommissioned: "#31403F",
  critical: "#E46D56",
  high: "#E46D56",
  medium: "#E5A93D",
  low: "#B7D84B",
};

function Machine({ obj, selected, onSelect }: { obj: TwinObject; selected: boolean; onSelect: (o: TwinObject) => void }) {
  const ref = useRef<THREE.Mesh>(null);
  const [hover, setHover] = useState(false);
  const baseColor = COLOR[(obj.status as keyof typeof COLOR)] ?? "#718083";
  const alertColor = obj.worst_severity ? COLOR[(obj.worst_severity as keyof typeof COLOR)] : null;

  useFrame(() => {
    if (ref.current && alertColor && (obj.worst_severity === "high" || obj.worst_severity === "critical")) {
      const m = ref.current.material as THREE.MeshStandardMaterial;
      m.emissiveIntensity = 0.35 + Math.sin(Date.now() / 380) * 0.2;
    }
  });

  return (
    <group position={[obj.x, 0, obj.z]} rotation={[0, obj.rotation_y, 0]}>
      <mesh
        ref={ref}
        position={[0, obj.height / 2, 0]}
        onClick={(e) => { e.stopPropagation(); onSelect(obj); }}
        onPointerOver={(e) => { e.stopPropagation(); setHover(true); document.body.style.cursor = "pointer"; }}
        onPointerOut={() => { setHover(false); document.body.style.cursor = "default"; }}
        castShadow
      >
        {obj.shape === "cylinder" ? (
          <cylinderGeometry args={[obj.width / 2, obj.width / 2, obj.height, 20]} />
        ) : (
          <boxGeometry args={[obj.width, obj.height, obj.depth]} />
        )}
        <meshStandardMaterial
          color={alertColor ?? baseColor}
          emissive={alertColor ?? baseColor}
          emissiveIntensity={selected || hover ? 0.55 : 0.18}
          metalness={0.55}
          roughness={0.42}
        />
      </mesh>
      {/* status light */}
      <mesh position={[0, obj.height + 0.12, 0]}>
        <sphereGeometry args={[0.09, 10, 10]} />
        <meshBasicMaterial color={alertColor ?? baseColor} />
      </mesh>
      {(hover || selected) && (
        <Html position={[0, obj.height + 0.5, 0]} center distanceFactor={14} style={{ pointerEvents: "none" }}>
          <div className="whitespace-nowrap rounded border border-edge bg-graphite/95 px-2 py-1 text-[10px] text-warm shadow">
            <div className="font-semibold">{obj.name}</div>
            <div className="num text-slate-orbit">{obj.asset_tag} · {obj.status.replace(/_/g, " ")}</div>
          </div>
        </Html>
      )}
    </group>
  );
}

export function TwinScene({ objects, widthM, depthM, onSelect }: { objects: TwinObject[]; widthM: number; depthM: number; onSelect: (o: TwinObject) => void }) {
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const floor = useMemo(() => ({ width: widthM, depth: depthM }), [widthM, depthM]);

  return (
    <Canvas shadows camera={{ position: [widthM * 0.62, widthM * 0.5, depthM * 1.05], fov: 42 }} dpr={[1, 1.75]}>
      <color attach="background" args={["#10171A"]} />
      <fog attach="fog" args={["#10171A", 60, 140]} />
      <ambientLight intensity={0.5} />
      <directionalLight position={[20, 34, 16]} intensity={1.15} castShadow shadow-mapSize={[1024, 1024]} />
      <directionalLight position={[-24, 16, -14]} intensity={0.35} color="#19B7A5" />

      <mesh rotation={[-Math.PI / 2, 0, 0]} receiveShadow>
        <planeGeometry args={[floor.width, floor.depth]} />
        <meshStandardMaterial color="#1B2426" metalness={0.1} roughness={0.95} />
      </mesh>
      <gridHelper args={[Math.max(floor.width, floor.depth), Math.round(Math.max(floor.width, floor.depth) / 2), "#31403F", "#263234"]} position={[0, 0.01, 0]} />

      {objects.map((o) => (
        <Machine
          key={o.id}
          obj={o}
          selected={selectedId === o.id}
          onSelect={(obj) => { setSelectedId(obj.id); onSelect(obj); }}
        />
      ))}

      <ContactShadows position={[0, 0.02, 0]} opacity={0.35} scale={Math.max(floor.width, floor.depth)} blur={2.2} far={6} />
      <OrbitControls
        makeDefault
        enablePan
        maxPolarAngle={Math.PI / 2.12}
        minDistance={6}
        maxDistance={Math.max(floor.width, floor.depth) * 2.2}
        target={[floor.width * 0.4, 0, floor.depth * 0.45]}
      />
    </Canvas>
  );
}
