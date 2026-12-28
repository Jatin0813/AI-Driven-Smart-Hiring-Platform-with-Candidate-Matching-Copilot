"use client";
import { useEffect, useRef } from "react";
import * as THREE from "three";

// A folded ribbon made of 3-D filaments. Its motion is time-based and only runs on screen.
export default function Scene() {
  const canvas = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const node = canvas.current!;
    const reduce = matchMedia("(prefers-reduced-motion: reduce)");
    let renderer: THREE.WebGLRenderer;
    try {
      renderer = new THREE.WebGLRenderer({
        canvas: node,
        antialias: true,
        alpha: true,
        powerPreference: "low-power",
      });
    } catch {
      return;
    }
    node.parentElement?.classList.add("webgl");
    const scene = new THREE.Scene(),
      camera = new THREE.PerspectiveCamera(38, 1, 0.1, 50);
    camera.position.z = 8;
    const seed = (() => {
      let x = 44;
      return () => {
        x = (Math.imul(1664525, x) + 1013904223) >>> 0;
        return x / 4294967296;
      };
    })();
    const positions = [],
      tones = [];
    const color = new THREE.Color();
    for (let i = 0; i < 850; i++) {
      const x = seed();
      positions.push(x * 15 - 7.5, seed() * 6 - 3, seed() * 3 - 2);
      color.set(seed() > 0.63 ? 0xffda8c : 0xb8dafa).multiplyScalar((0.18 + 0.78 * seed()) * (0.28 + x));
      tones.push(color.r, color.g, color.b);
    }
    const geo = new THREE.BufferGeometry();
    geo.setAttribute("position", new THREE.Float32BufferAttribute(positions, 3));
    geo.setAttribute("color", new THREE.Float32BufferAttribute(tones, 3));
    const dust = new THREE.Points(
      geo,
      new THREE.PointsMaterial({
        vertexColors: true,
        transparent: true,
        opacity: 0.76,
        size: 0.014,
        depthWrite: false,
      }),
    );
    scene.add(dust);
    const lines = Array.from({ length: 38 }, (_, i) => {
      const g = new THREE.BufferGeometry();
      g.setAttribute("position", new THREE.Float32BufferAttribute(new Float32Array(185 * 3), 3));
      const line = new THREE.Line(
        g,
        new THREE.LineBasicMaterial({
          color: i < 13 ? 0xf7cd88 : 0x81afdf,
          depthWrite: false,
          transparent: true,
          opacity: i === 1 ? 0.48 : i < 13 ? 0.19 : 0.12,
        }),
      );
      line.frustumCulled = false;
      scene.add(line);
      return line;
    });
    let width = 1,
      frame = 0,
      last = 0,
      visible = false,
      px = 0,
      py = 0;
    const paint = (ms: number) => {
      const t = reduce.matches ? 0 : ms * 0.00037;
      dust.rotation.z = t * 0.025;
      dust.scale.x = width / 13;
      camera.position.x += ((reduce.matches ? 0 : px) * 0.12 - camera.position.x) * 0.08;
      camera.position.y += ((reduce.matches ? 0 : py) * 0.12 - camera.position.y) * 0.08;
      lines.forEach((line, i) => {
        const a = line.geometry.getAttribute("position"),
          s = i / 37;
        for (let j = 0; j < 185; j++) {
          const u = j / 184,
            angle = u * 7.3 + s * 2.2 + t * 0.36;
          const y =
            -1.65 +
            0.78 * Math.sin(7 * u + 0.87 + t * 0.25) +
            s * 0.82 * Math.sin(angle) +
            3.2 * Math.pow(u, 5) +
            0.21 * Math.cos(t + u * 11);
          const z = 0.75 * Math.cos(angle) * s + 0.45 * Math.sin(u * 10 + t);
          a.setXYZ(j, (u - 0.5) * width * 1.23, y, z);
        }
        a.needsUpdate = true;
      });
      renderer.render(scene, camera);
    };
    const loop = (time: number) => {
      if (time - last > 33) {
        paint(time);
        last = time;
      }
      frame = requestAnimationFrame(loop);
    };
    const sync = () => {
      cancelAnimationFrame(frame);
      if (visible) {
        paint(performance.now());
        if (!reduce.matches) frame = requestAnimationFrame(loop);
      }
    };
    const resize = new ResizeObserver(() => {
      const w = node.clientWidth,
        h = node.clientHeight;
      if (!w || !h) return;
      renderer.setPixelRatio(Math.min(1.65, devicePixelRatio));
      renderer.setSize(w, h, false);
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      width = 5.52 * camera.aspect;
      sync();
    });
    const observer = new IntersectionObserver((e) => {
      visible = e[0].isIntersecting;
      sync();
    });
    const pointer = (e: PointerEvent) => {
      px = e.clientX / innerWidth - 0.5;
      py = e.clientY / innerHeight - 0.5;
    };
    resize.observe(node);
    observer.observe(node);
    window.addEventListener("pointermove", pointer, { passive: true });
    reduce.addEventListener("change", sync);
    return () => {
      cancelAnimationFrame(frame);
      resize.disconnect();
      observer.disconnect();
      window.removeEventListener("pointermove", pointer);
      reduce.removeEventListener("change", sync);
      node.parentElement?.classList.remove("webgl");
      [...lines, dust].forEach((o) => {
        o.geometry.dispose();
        o.material.dispose();
      });
      renderer.dispose();
    };
  }, []);
  return <canvas aria-hidden="true" ref={canvas} />;
}
