/** Draws the Create space, and answers where things are on screen. */
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { TransformControls } from "three/addons/controls/TransformControls.js";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";
import type { Stage } from "./manipulate";
import { clampSize, type Placement, type Point, type Shape, type SpaceObject, type Style, type Vec3 } from "./types";

export type MouseTool = "translate" | "scale" | "rotate";

const HOME = new THREE.Vector3(55, 45, 90);
const RAD = Math.PI / 180;
/** A pinch this close beside an object still takes it, as a share of the view's height. */
const FORGIVING = 0.045;

/** A floor in 10 cm squares. Short lines, because drivers clip very long ones unevenly. */
function gridFloor(): THREE.LineSegments {
  const [half, step] = [300, 10];
  const points: number[] = [];
  for (let line = -half; line <= half; line += step) {
    for (let from = -half; from < half; from += step) {
      points.push(from, 0, line, from + step, 0, line, line, 0, from, line, 0, from + step);
    }
  }
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute("position", new THREE.Float32BufferAttribute(points, 3));
  const lines = new THREE.LineSegments(geometry, new THREE.LineBasicMaterial());
  lines.position.y = -0.05; // Just under what stands on it, so the two don't flicker.
  return lines;
}

/** Fit a shape into the unit box, so its size is its size in centimetres. */
function unit(geometry: THREE.BufferGeometry): THREE.BufferGeometry {
  geometry.computeBoundingBox();
  const { min, max } = geometry.boundingBox!;
  const size = max.clone().sub(min);
  return geometry
    .translate(-(min.x + max.x) / 2, -(min.y + max.y) / 2, -(min.z + max.z) / 2)
    .scale(1 / size.x, 1 / size.y, 1 / size.z);
}

function cutOut(outline: THREE.Shape): THREE.BufferGeometry {
  return unit(new THREE.ExtrudeGeometry(outline, { depth: 1, bevelEnabled: false, curveSegments: 24 }));
}

/** Spin a profile, given as distances from the middle and heights, around the upright axis. */
function spun(profile: [number, number][]): THREE.BufferGeometry {
  return unit(new THREE.LatheGeometry(profile.map(([x, y]) => new THREE.Vector2(x, y)), 48));
}

export interface SpaceColors {
  night: string;
  floor: string;
  /** An edge that stands out from the background. */
  marked: string;
  /** Whether what is behind the canvas should show. */
  clear: boolean;
  backdrop: "plain" | "fade" | "stars";
  ground: "grid" | "dots" | "solid" | "none";
}

/** A picture that goes from the background color at the top to the floor's at the bottom. */
function fading(top: string, bottom: string): THREE.Texture {
  const canvas = document.createElement("canvas");
  canvas.width = 4;
  canvas.height = 512;
  const context = canvas.getContext("2d")!;
  const colors = context.createLinearGradient(0, 0, 0, 512);
  colors.addColorStop(0.15, top);
  colors.addColorStop(1, bottom);
  context.fillStyle = colors;
  context.fillRect(0, 0, 4, 512);
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  return texture;
}

/** Points all around, too far away to reach. */
function starfield(): THREE.Points {
  const places: number[] = [];
  const at = new THREE.Vector3();
  for (let i = 0; i < 1600; i++) places.push(...at.randomDirection().multiplyScalar(9000).toArray());
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute("position", new THREE.Float32BufferAttribute(places, 3));
  const look = new THREE.PointsMaterial({ size: 1.8, sizeAttenuation: false, fog: false, transparent: true, opacity: 0.8 });
  const stars = new THREE.Points(geometry, look);
  stars.frustumCulled = false;
  return stars;
}

/** The other floors: a dot at every crossing, or one even surface. */
function dottedFloor(): THREE.Points {
  const places: number[] = [];
  for (let x = -300; x <= 300; x += 10) for (let z = -300; z <= 300; z += 10) places.push(x, 0, z);
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute("position", new THREE.Float32BufferAttribute(places, 3));
  const dots = new THREE.Points(geometry, new THREE.PointsMaterial({ size: 1.1 }));
  dots.position.y = -0.05;
  return dots;
}

function solidFloor(): THREE.Mesh {
  const geometry = new THREE.CircleGeometry(600, 64).rotateX(-Math.PI / 2);
  const surface = new THREE.Mesh(geometry, new THREE.MeshBasicMaterial({ side: THREE.DoubleSide }));
  surface.position.y = -0.1;
  return surface;
}

type Drawn = THREE.Object3D & { geometry: THREE.BufferGeometry; material: THREE.Material | THREE.Material[] };

function discard(object: Drawn): void {
  object.removeFromParent();
  object.geometry.dispose();
  (object.material as THREE.Material).dispose();
}

function geometryFor(shape: Shape): THREE.BufferGeometry {
  switch (shape) {
    case "box":
      return new THREE.BoxGeometry(1, 1, 1);
    case "sphere":
      return new THREE.SphereGeometry(0.5, 40, 24);
    case "cylinder":
      return new THREE.CylinderGeometry(0.5, 0.5, 1, 48);
    case "cone":
      return new THREE.ConeGeometry(0.5, 1, 48);
    case "pyramid": {
      // Four sides, turned and widened so its square base fills the unit box.
      const geometry = new THREE.ConeGeometry(Math.SQRT1_2, 1, 4);
      return geometry.rotateY(Math.PI / 4);
    }
    case "ring": {
      const geometry = new THREE.TorusGeometry(0.4, 0.1, 20, 64);
      return geometry.rotateX(Math.PI / 2).scale(1, 5, 1);
    }
    case "wedge":
      return cutOut(new THREE.Shape([new THREE.Vector2(0, 0), new THREE.Vector2(1, 0), new THREE.Vector2(0, 1)]));
    case "tube":
      return spun([[0.35, 0], [0.5, 0], [0.5, 1], [0.35, 1], [0.35, 0]]);
    case "dome": {
      const curve = Array.from({ length: 17 }, (_, i): [number, number] => {
        const angle = (i / 16) * (Math.PI / 2);
        return [Math.cos(angle), Math.sin(angle)];
      });
      return spun([[0, 0], ...curve]);
    }
    case "star": {
      const points = Array.from({ length: 10 }, (_, i) => {
        const angle = Math.PI / 2 + (i * Math.PI) / 5;
        const far = i % 2 ? 0.42 : 1;
        return new THREE.Vector2(Math.cos(angle) * far, Math.sin(angle) * far);
      });
      return cutOut(new THREE.Shape(points));
    }
    case "heart": {
      const outline = new THREE.Shape();
      outline.moveTo(0, -1);
      outline.bezierCurveTo(-0.5, -0.55, -1.1, -0.1, -1.1, 0.4);
      outline.bezierCurveTo(-1.1, 1.05, -0.25, 1.15, 0, 0.55);
      outline.bezierCurveTo(0.25, 1.15, 1.1, 1.05, 1.1, 0.4);
      outline.bezierCurveTo(1.1, -0.1, 0.5, -0.55, 0, -1);
      return cutOut(outline);
    }
  }
}

interface Finish {
  opacity: number;
  emissive: number;
  roughness: number;
  metalness: number;
  /** Whether it mirrors a room around it. */
  reflects: boolean;
  edges: number;
}

const FINISHES: Record<Style, Finish> = {
  hologram: { opacity: 0.13, emissive: 0.3, roughness: 0.45, metalness: 0.1, reflects: false, edges: 0.9 },
  solid: { opacity: 1, emissive: 0.04, roughness: 0.45, metalness: 0.1, reflects: false, edges: 0.25 },
  wireframe: { opacity: 0, emissive: 0, roughness: 0.45, metalness: 0.1, reflects: false, edges: 0.9 },
  glass: { opacity: 0.35, emissive: 0, roughness: 0.04, metalness: 0.2, reflects: true, edges: 0.12 },
  metal: { opacity: 1, emissive: 0, roughness: 0.22, metalness: 1, reflects: true, edges: 0 },
  glow: { opacity: 1, emissive: 0.85, roughness: 0.9, metalness: 0, reflects: false, edges: 0 },
};

class Item {
  readonly mesh: THREE.Mesh<THREE.BufferGeometry, THREE.MeshStandardMaterial>;
  private edges: THREE.LineSegments<THREE.BufferGeometry, THREE.LineBasicMaterial>;

  constructor(public data: SpaceObject) {
    const geometry = geometryFor(data.shape);
    this.mesh = new THREE.Mesh(geometry, new THREE.MeshStandardMaterial({ roughness: 0.45, metalness: 0.1 }));
    this.mesh.userData.id = data.id;
    // Round shapes would have hardly any edges at the usual angle.
    const angle = data.shape === "sphere" || data.shape === "ring" ? 5 : 20;
    const lines =
      data.shape === "sphere"
        ? new THREE.WireframeGeometry(new THREE.SphereGeometry(0.5, 16, 10))
        : new THREE.EdgesGeometry(geometry, angle);
    this.edges = new THREE.LineSegments(lines, new THREE.LineBasicMaterial({ transparent: true }));
    this.edges.raycast = () => {};
    this.mesh.add(this.edges);
  }

  place({ position, size, rotation }: Placement): void {
    this.mesh.position.set(...position);
    this.mesh.scale.set(...size);
    this.mesh.rotation.set(rotation[0] * RAD, rotation[1] * RAD, rotation[2] * RAD);
    this.mesh.updateMatrixWorld();
  }

  placement(): Placement {
    const { position: p, scale: s, rotation: r } = this.mesh;
    return {
      position: [p.x, p.y, p.z],
      size: [clampSize(s.x), clampSize(s.y), clampSize(s.z)],
      rotation: [r.x / RAD, r.y / RAD, r.z / RAD],
    };
  }

  look(marked: boolean, markedColor: string, room: () => THREE.Texture): void {
    const { color, style } = this.data;
    const { material } = this.mesh;
    const finish = FINISHES[style];
    const clear = finish.opacity < 1;
    material.color.set(color);
    material.emissive.set(color);
    material.emissiveIntensity = finish.emissive + (marked ? 0.18 : 0);
    material.roughness = finish.roughness;
    material.metalness = finish.metalness;
    material.opacity = finish.opacity + (style === "hologram" && marked ? 0.05 : 0);
    const around = finish.reflects ? room() : null;
    if (material.transparent !== clear || material.envMap !== around) material.needsUpdate = true;
    material.envMap = around;
    material.transparent = clear;
    material.depthWrite = !clear;
    material.side = clear || this.data.shape === "tube" ? THREE.DoubleSide : THREE.FrontSide;
    this.edges.material.color.set(marked ? markedColor : color);
    this.edges.material.opacity = marked ? 0.9 : finish.edges;
    this.edges.visible = this.edges.material.opacity > 0;
  }

  dispose(): void {
    this.mesh.removeFromParent();
    this.mesh.geometry.dispose();
    this.mesh.material.dispose();
    this.edges.geometry.dispose();
    this.edges.material.dispose();
  }
}

export interface ViewEvents {
  onSelect: (id: number | null) => void;
  /** While something moves, before it is let go. */
  onPreview: (id: number, placement: Placement) => void;
  onMoved: (id: number, before: Placement, after: Placement) => void;
}

export class SpaceView implements Stage {
  private renderer: THREE.WebGLRenderer;
  private scene = new THREE.Scene();
  private ground: Drawn | null = null;
  private groundKind: SpaceColors["ground"] = "none";
  private stars: THREE.Points | null = null;
  private fade: THREE.Texture | null = null;
  private marked = "#ffffff";
  private camera = new THREE.PerspectiveCamera(42, 1, 0.5, 20_000);
  private orbit: OrbitControls;
  private gizmo: TransformControls;
  private items = new Map<number, Item>();
  private selected: number | null = null;
  private hovered: number | null = null;
  private held: number | null = null;
  private beforeDrag: Placement | null = null;
  private ray = new THREE.Raycaster();
  private frame = 0;
  private surroundings: THREE.WebGLRenderTarget | null = null;
  private resizing: ResizeObserver;
  private stopListening: () => void;

  constructor(private canvas: HTMLCanvasElement, private events: ViewEvents) {
    this.renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true });
    this.renderer.setPixelRatio(Math.min(2, window.devicePixelRatio));
    const sun = new THREE.DirectionalLight("#ffffff", 2.2);
    sun.position.set(1, 2, 1.5);
    this.scene.add(new THREE.HemisphereLight("#bfe6ff", "#0a1424", 1.4), sun);
    this.camera.position.copy(HOME);

    this.orbit = new OrbitControls(this.camera, canvas);
    this.orbit.minDistance = 5;
    this.orbit.maxDistance = 6000;
    this.orbit.target.set(0, 10, 0);
    this.orbit.update();
    this.orbit.addEventListener("change", this.draw);

    this.gizmo = new TransformControls(this.camera, canvas);
    this.gizmo.setSize(0.8);
    this.gizmo.addEventListener("change", this.draw);
    this.gizmo.addEventListener("dragging-changed", ({ value }) => this.dragged(Boolean(value)));
    this.gizmo.addEventListener("objectChange", () => {
      const item = this.gizmoItem();
      if (item) this.events.onPreview(item.data.id, item.placement());
    });
    this.scene.add(this.gizmo.getHelper());

    this.stopListening = this.listenForClicks();
    this.resizing = new ResizeObserver(() => this.fitCanvas());
    this.resizing.observe(canvas.parentElement!);
    this.fitCanvas();
  }

  dispose(): void {
    cancelAnimationFrame(this.frame);
    this.resizing.disconnect();
    this.stopListening();
    this.gizmo.detach();
    this.gizmo.dispose();
    this.orbit.dispose();
    this.items.forEach((item) => item.dispose());
    this.items.clear();
    if (this.ground) discard(this.ground);
    if (this.stars) discard(this.stars);
    this.fade?.dispose();
    this.surroundings?.dispose();
    this.renderer.dispose();
  }

  /** What shiny objects mirror. Made the first time one needs it. */
  private room = (): THREE.Texture => {
    if (!this.surroundings) {
      const maker = new THREE.PMREMGenerator(this.renderer);
      const scene = new RoomEnvironment();
      this.surroundings = maker.fromScene(scene, 0.04);
      scene.dispose();
      maker.dispose();
    }
    return this.surroundings.texture;
  };

  /** Draw once, soon. Nothing is drawn while nothing changes. */
  private draw = (): void => {
    this.frame ||= requestAnimationFrame(() => {
      this.frame = 0;
      this.renderer.render(this.scene, this.camera);
    });
  };

  private fitCanvas(): void {
    const { clientWidth: width, clientHeight: height } = this.canvas.parentElement!;
    if (!width || !height) return;
    this.renderer.setSize(width, height, false);
    this.camera.aspect = width / height;
    this.camera.updateProjectionMatrix();
    this.draw();
  }

  private listenForClicks(): () => void {
    let down: { x: number; y: number } | null = null;
    const start = (event: PointerEvent) => {
      down = event.button === 0 && !this.gizmo.dragging && !this.gizmo.axis ? event : null;
    };
    const end = (event: PointerEvent) => {
      // A drag turns the view. Only a press that stays in place chooses something.
      if (down && Math.hypot(event.clientX - down.x, event.clientY - down.y) < 5) {
        const box = this.canvas.getBoundingClientRect();
        const at = { x: (event.clientX - box.left) / box.width, y: (event.clientY - box.top) / box.height };
        this.events.onSelect(this.hit(at));
      }
      down = null;
    };
    this.canvas.addEventListener("pointerdown", start);
    this.canvas.addEventListener("pointerup", end);
    return () => {
      this.canvas.removeEventListener("pointerdown", start);
      this.canvas.removeEventListener("pointerup", end);
    };
  }

  private gizmoItem(): Item | undefined {
    return this.gizmo.object ? this.items.get(this.gizmo.object.userData.id) : undefined;
  }

  private dragged(started: boolean): void {
    this.orbit.enabled = !started;
    const item = this.gizmoItem();
    if (!item) return;
    if (started) {
      this.beforeDrag = item.placement();
      this.held = item.data.id;
    } else {
      this.held = null;
      item.place(item.placement()); // Clears a size dragged through zero.
      if (this.beforeDrag) this.events.onMoved(item.data.id, this.beforeDrag, item.placement());
      this.beforeDrag = null;
    }
  }

  setColors({ night, floor, marked, clear, backdrop, ground }: SpaceColors): void {
    this.fade?.dispose();
    this.fade = backdrop === "fade" ? fading(night, floor) : null;
    this.scene.background = clear ? null : (this.fade ?? new THREE.Color(night));
    // Distant lines sink into the background. A fade has no single color to sink into there.
    this.scene.fog = new THREE.Fog(this.fade ? floor : night, 200, 900);
    this.setGround(ground, floor);
    if (backdrop === "stars" && !this.stars) this.scene.add((this.stars = starfield()));
    if (backdrop !== "stars" && this.stars) {
      discard(this.stars);
      this.stars = null;
    }
    (this.stars?.material as THREE.PointsMaterial | undefined)?.color.set(marked);
    this.marked = marked;
    this.refresh();
  }

  private setGround(kind: SpaceColors["ground"], color: string): void {
    if (kind !== this.groundKind) {
      if (this.ground) discard(this.ground);
      this.ground = { grid: gridFloor, dots: dottedFloor, solid: solidFloor, none: () => null }[kind]();
      this.groundKind = kind;
      if (this.ground) this.scene.add(this.ground);
    }
    (this.ground?.material as THREE.LineBasicMaterial | undefined)?.color.set(color);
  }

  setMouseTool(tool: MouseTool): void {
    this.gizmo.setMode(tool);
    this.draw();
  }

  /** The mouse handles only get in the way of hands. */
  showHandles(on: boolean): void {
    this.gizmo.enabled = on;
    this.gizmo.getHelper().visible = on;
    this.draw();
  }

  /** Show what Core has. The object being held keeps following the hand. */
  show(objects: SpaceObject[], selected: number | null): void {
    const wanted = new Map(objects.map((object) => [object.id, object]));
    for (const [id, item] of this.items) {
      if (wanted.get(id)?.shape === item.data.shape) continue;
      if (this.gizmo.object === item.mesh) this.gizmo.detach();
      if (this.held === id) this.held = null;
      item.dispose();
      this.items.delete(id);
    }
    for (const object of objects) {
      let item = this.items.get(object.id);
      if (!item) {
        item = new Item(object);
        this.items.set(object.id, item);
        this.scene.add(item.mesh);
      }
      item.data = object;
      if (this.held !== object.id) item.place(object);
    }
    this.selected = selected;
    this.refresh();
  }

  hold(id: number | null): void {
    this.held = id;
    this.refresh();
  }

  hover(id: number | null): void {
    if (id === this.hovered) return;
    this.hovered = id;
    this.refresh();
  }

  private refresh(): void {
    for (const [id, item] of this.items) {
      item.look(id === this.selected || id === this.hovered, this.marked, this.room);
    }
    const mesh = this.selected !== null ? this.items.get(this.selected)?.mesh : undefined;
    if (!mesh) this.gizmo.detach();
    else if (this.gizmo.object !== mesh) this.gizmo.attach(mesh);
    this.draw();
  }

  /** Move back until everything can be seen, keeping the direction. */
  showEverything(): void {
    const box = new THREE.Box3();
    for (const { mesh } of this.items.values()) box.expandByObject(mesh);
    if (box.isEmpty()) box.set(new THREE.Vector3(-20, 0, -20), new THREE.Vector3(20, 20, 20));
    const ball = box.getBoundingSphere(new THREE.Sphere());
    const half = (this.camera.fov / 2) * RAD;
    const narrow = Math.min(half, Math.atan(Math.tan(half) * this.camera.aspect));
    const distance = Math.max(110, (ball.radius * 1.25) / Math.sin(narrow));
    const direction = this.camera.position.clone().sub(this.orbit.target).normalize();
    this.orbit.target.copy(ball.center);
    this.camera.position.copy(ball.center).addScaledVector(direction, distance);
    this.orbit.update();
    this.draw();
  }

  /** Whether an object is completely inside the view. */
  canSee(id: number): boolean {
    const item = this.items.get(id);
    if (!item) return true;
    this.camera.updateMatrixWorld();
    const { min, max } = new THREE.Box3().setFromObject(item.mesh);
    return [min.x, max.x].every((x) =>
      [min.y, max.y].every((y) =>
        [min.z, max.z].every((z) => {
          const at = new THREE.Vector3(x, y, z).project(this.camera);
          return Math.abs(at.x) < 0.95 && Math.abs(at.y) < 0.95 && at.z < 1;
        }),
      ),
    );
  }

  // What hands need to know

  aspect(): number {
    return this.camera.aspect;
  }

  private aim(at: Point): THREE.Raycaster {
    this.camera.updateMatrixWorld();
    this.ray.setFromCamera(new THREE.Vector2(at.x * 2 - 1, 1 - at.y * 2), this.camera);
    return this.ray;
  }

  private hit(at: Point): number | null {
    const meshes = [...this.items.values()].map((item) => item.mesh);
    const [first] = this.aim(at).intersectObjects(meshes, false);
    return first ? (first.object.userData.id as number) : null;
  }

  pick(at: Point): number | null {
    const exact = this.hit(at);
    if (exact !== null) return exact;
    for (let i = 0; i < 8; i++) {
      const angle = (i * Math.PI) / 4;
      const x = at.x + (Math.cos(angle) * FORGIVING) / this.camera.aspect;
      const near = this.hit({ x, y: at.y + Math.sin(angle) * FORGIVING });
      if (near !== null) return near;
    }
    return null;
  }

  placement(id: number): Placement | null {
    return this.items.get(id)?.placement() ?? null;
  }

  shift(position: Vec3, from: Point, to: Point): Vec3 {
    const facing = this.camera.getWorldDirection(new THREE.Vector3());
    const plane = new THREE.Plane().setFromNormalAndCoplanarPoint(facing, new THREE.Vector3(...position));
    const start = this.aim(from).ray.intersectPlane(plane, new THREE.Vector3());
    const end = this.aim(to).ray.intersectPlane(plane, new THREE.Vector3());
    if (!start || !end) return [0, 0, 0];
    return end.sub(start).toArray() as Vec3;
  }

  sideAlong(id: number, direction: Point): 0 | 1 | 2 {
    const mesh = this.items.get(id)?.mesh;
    if (!mesh) return 0;
    this.camera.updateMatrixWorld();
    const turn = new THREE.Matrix3().setFromMatrix4(this.camera.matrixWorldInverse);
    const along = [0, 1, 2].map((side) => {
      const axis = new THREE.Vector3().setComponent(side, 1).applyQuaternion(mesh.quaternion);
      axis.applyMatrix3(turn);
      return Math.abs(axis.x * direction.x - axis.y * direction.y);
    });
    return along.indexOf(Math.max(...along)) as 0 | 1 | 2;
  }

  preview(id: number, placement: Placement): void {
    this.items.get(id)?.place(placement);
    this.events.onPreview(id, placement);
    this.draw();
  }

  turnView(across: number, down: number): void {
    const offset = this.camera.position.clone().sub(this.orbit.target);
    const ball = new THREE.Spherical().setFromVector3(offset);
    ball.theta -= across * Math.PI * 1.5;
    ball.phi = Math.min(Math.PI * 0.95, Math.max(0.05, ball.phi - down * Math.PI));
    this.camera.position.copy(this.orbit.target).add(offset.setFromSpherical(ball));
    this.orbit.update();
    this.draw();
  }

  zoomView(factor: number): void {
    const offset = this.camera.position.clone().sub(this.orbit.target);
    offset.setLength(Math.min(6000, Math.max(5, offset.length() / factor)));
    this.camera.position.copy(this.orbit.target).add(offset);
    this.orbit.update();
    this.draw();
  }
}
