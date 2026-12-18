import {
  BackSide,
  BufferGeometry,
  CatmullRomCurve3,
  CircleGeometry,
  CylinderGeometry,
  DataTexture,
  ExtrudeGeometry,
  Float32BufferAttribute,
  Group,
  Mesh,
  MeshToonMaterial,
  NearestFilter,
  RGBAFormat,
  Scene,
  ShaderMaterial,
  Shape,
  SphereGeometry,
  SRGBColorSpace,
  TorusGeometry,
  TubeGeometry,
  Vector3,
  type ColorRepresentation,
} from 'three'

const palette = {
  ink: '#11121c',
  navy: '#252d58',
  lavender: '#b9a3ee',
  lilac: '#e4d8ff',
  yellow: '#f3ca57',
  cream: '#fff0b9',
  mint: '#78cdb3',
  white: '#fffdf5',
}

function toonSteps() {
  const data = new Uint8Array([
    104, 104, 104, 255,
    174, 174, 174, 255,
    255, 255, 255, 255,
  ])
  const texture = new DataTexture(data, 3, 1, RGBAFormat)
  texture.magFilter = NearestFilter
  texture.minFilter = NearestFilter
  texture.colorSpace = SRGBColorSpace
  texture.needsUpdate = true
  return texture
}

function createMaterials() {
  const gradientMap = toonSteps()
  const outline = new ShaderMaterial({
    side: BackSide,
    depthWrite: false,
    vertexShader: `
      uniform float outlineWidth;
      void main() {
        vec3 expanded = position + normal * outlineWidth;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(expanded, 1.0);
      }
    `,
    fragmentShader: `
      void main() { gl_FragColor = vec4(0.055, 0.06, 0.09, 1.0); }
    `,
    uniforms: { outlineWidth: { value: 0.035 } },
  })
  const toonMaterials: MeshToonMaterial[] = []
  const toon = (color: ColorRepresentation, extra: { flatShading?: boolean } = {}) => {
    const material = new MeshToonMaterial({ color, gradientMap, ...extra })
    material.userData.outlineMaterial = outline
    toonMaterials.push(material)
    return material
  }
  return { gradientMap, toon, outline, toonMaterials }
}

function addOutlined(
  parent: Group,
  geometry: BufferGeometry,
  material: MeshToonMaterial,
  options: { position?: Vector3; rotation?: Vector3; scale?: Vector3; outlineWidth?: number } = {},
) {
  const part = new Group()
  const outlineMaterial = (material.userData.outlineMaterial as ShaderMaterial).clone()
  if (options.outlineWidth !== undefined) outlineMaterial.uniforms.outlineWidth.value = options.outlineWidth
  const outline = new Mesh(geometry, outlineMaterial)
  outline.renderOrder = 0
  const surface = new Mesh(geometry, material)
  surface.renderOrder = 1
  part.add(outline, surface)
  if (options.position) part.position.copy(options.position)
  if (options.rotation) part.rotation.set(options.rotation.x, options.rotation.y, options.rotation.z)
  if (options.scale) part.scale.copy(options.scale)
  parent.add(part)
  return part
}

function createRotorGeometry() {
  const geometry = new BufferGeometry()
  const radialSegments = 56
  const verticalSegments = 36
  const positions: number[] = []
  const indices: number[] = []

  for (let row = 0; row <= verticalSegments; row += 1) {
    const t = row / verticalSegments
    const envelope = Math.pow(Math.sin(Math.PI * t), 0.76)
    for (let column = 0; column <= radialSegments; column += 1) {
      const angle = (column / radialSegments) * Math.PI * 2
      const radius = 0.51 * envelope * (
        0.76 + 0.19 * Math.cos(angle - t * 1.8) + 0.11 * Math.sin(angle * 2 + t * 4.3)
      )
      const centerX = 0.2 * Math.sin(Math.PI * t) + 0.1 * (t - 0.5)
      const centerZ = 0.12 * Math.sin(t * Math.PI * 2)
      const x = centerX + radius * Math.cos(angle)
      const z = centerZ + radius * Math.sin(angle)
      const y = (t - 0.5) * 1.43 + 0.11 * Math.sin(Math.PI * t) * Math.cos(angle + t * 2)
      positions.push(x, y, z)
    }
  }

  for (let row = 0; row < verticalSegments; row += 1) {
    for (let column = 0; column < radialSegments; column += 1) {
      const current = row * (radialSegments + 1) + column
      const next = current + radialSegments + 1
      indices.push(current, next, current + 1, next, next + 1, current + 1)
    }
  }
  geometry.setAttribute('position', new Float32BufferAttribute(positions, 3))
  geometry.setIndex(indices)
  geometry.computeVertexNormals()
  return geometry
}

function createOpenRing(radiusX: number, radiusY: number, tilt: Vector3) {
  const points: Vector3[] = []
  const start = 0.44
  const sweep = Math.PI * 2 - 0.84
  for (let index = 0; index <= 64; index += 1) {
    const angle = start + (index / 64) * sweep
    points.push(new Vector3(radiusX * Math.cos(angle), radiusY * Math.sin(angle), 0))
  }
  const curve = new CatmullRomCurve3(points, false, 'centripetal')
  const group = new Group()
  group.rotation.set(tilt.x, tilt.y, tilt.z)
  return { geometry: new TubeGeometry(curve, 100, 0.047, 9, false), group }
}

function addRod(parent: Group, start: Vector3, end: Vector3, material: MeshToonMaterial) {
  const direction = new Vector3().subVectors(end, start)
  const length = direction.length()
  const geometry = new CylinderGeometry(0.055, 0.072, length, 10, 1)
  const part = addOutlined(parent, geometry, material, { outlineWidth: 0.018 })
  part.position.copy(start).add(end).multiplyScalar(0.5)
  part.quaternion.setFromUnitVectors(new Vector3(0, 1, 0), direction.normalize())
  return part
}

export function buildGyro(scene: Scene) {
  const materials = createMaterials()
  const root = new Group()
  scene.add(root)

  const { toon } = materials
  const outerRing = createOpenRing(1.54, 1.68, new Vector3(0.88, 0.16, -0.32))
  const innerRing = createOpenRing(1.15, 1.29, new Vector3(-0.7, 0.68, 0.53))
  const outerBaseQuaternion = outerRing.group.quaternion.clone()
  const innerWorldQuaternion = innerRing.group.quaternion.clone()
  const inverseOuterBase = outerBaseQuaternion.clone().invert()
  const inverseInnerWorld = innerWorldQuaternion.clone().invert()
  const innerGimbal = new Group()
  const innerBaseQuaternion = inverseOuterBase.clone().multiply(innerWorldQuaternion)
  innerGimbal.quaternion.copy(innerBaseQuaternion)
  innerRing.group.quaternion.identity()
  root.add(outerRing.group)
  outerRing.group.add(innerGimbal)
  innerGimbal.add(innerRing.group)
  addOutlined(outerRing.group, outerRing.geometry, toon(palette.navy), { outlineWidth: 0.039 })
  addOutlined(innerRing.group, innerRing.geometry, toon(palette.lavender), { outlineWidth: 0.038 })

  const rotorAssembly = new Group()
  rotorAssembly.rotation.set(0.16, 0.12, -0.24)
  const rotorBaseQuaternion = rotorAssembly.quaternion.clone()
  rotorAssembly.quaternion.copy(inverseInnerWorld).multiply(rotorBaseQuaternion)
  innerGimbal.add(rotorAssembly)
  const rotorSpin = new Group()
  rotorAssembly.add(rotorSpin)
  addOutlined(rotorSpin, createRotorGeometry(), toon(palette.yellow), { outlineWidth: 0.045 })

  const innerAttachments = new Group()
  innerAttachments.quaternion.copy(inverseInnerWorld)
  innerGimbal.add(innerAttachments)

  const hubGeometry = new CylinderGeometry(0.3, 0.34, 0.24, 12, 1)
  addOutlined(innerAttachments, hubGeometry, toon(palette.mint), {
    rotation: new Vector3(Math.PI / 2, 0, 0),
    position: new Vector3(0.38, 0, 0.68),
    outlineWidth: 0.04,
  })
  addOutlined(innerAttachments, new CylinderGeometry(0.105, 0.105, 0.1, 12), toon(palette.ink), {
    rotation: new Vector3(Math.PI / 2, 0, 0),
    position: new Vector3(0.38, 0, 0.88),
    outlineWidth: 0.015,
  })
  addOutlined(innerAttachments, new TorusGeometry(0.2, 0.026, 6, 24), toon(palette.white), {
    position: new Vector3(0.38, 0, 0.89),
    outlineWidth: 0.012,
  })

  addRod(innerAttachments, new Vector3(-0.06, 0.28, 0.02), new Vector3(-0.3, 0.64, 0.06), toon(palette.ink))
  addRod(innerAttachments, new Vector3(0.12, -0.27, -0.02), new Vector3(0.46, -0.72, 0.02), toon(palette.ink))

  const counterweightShape = new Shape()
  counterweightShape.moveTo(-0.14, -0.3)
  counterweightShape.quadraticCurveTo(-0.34, -0.18, -0.28, 0.12)
  counterweightShape.lineTo(-0.06, 0.3)
  counterweightShape.quadraticCurveTo(0.16, 0.35, 0.22, 0.1)
  counterweightShape.lineTo(0.34, -0.17)
  counterweightShape.quadraticCurveTo(0.2, -0.36, -0.14, -0.3)
  const counterweightGeometry = new ExtrudeGeometry(counterweightShape, {
    depth: 0.2,
    bevelEnabled: true,
    bevelSegments: 2,
    steps: 1,
    bevelSize: 0.055,
    bevelThickness: 0.06,
  })
  addOutlined(innerAttachments, counterweightGeometry, toon(palette.cream), {
    position: new Vector3(0.51, -0.83, 0.04),
    rotation: new Vector3(0.2, 0, -0.18),
    outlineWidth: 0.035,
  })

  for (const [ring, angles] of [[outerRing, [0.44, 0.44 + Math.PI * 2 - 0.84]], [innerRing, [0.44, 0.44 + Math.PI * 2 - 0.84]]] as const) {
    const [radiusX, radiusY] = ring === outerRing ? [1.54, 1.68] : [1.15, 1.29]
    for (const angle of angles) {
      addOutlined(ring.group, new SphereGeometry(0.078, 12, 10), toon(palette.cream), {
        position: new Vector3(radiusX * Math.cos(angle), radiusY * Math.sin(angle), 0),
        outlineWidth: 0.018,
      })
    }
  }

  const shadow = new Mesh(new CircleGeometry(0.9, 32), toon('#35334a'))
  shadow.rotation.x = -Math.PI / 2
  shadow.position.set(0.08, -1.55, -0.08)
  shadow.scale.set(1.4, 0.55, 1)
  shadow.renderOrder = -1
  root.add(shadow)

  return {
    root,
    outerGimbal: outerRing.group,
    innerGimbal,
    rotorSpin,
    baseQuaternions: {
      outer: outerBaseQuaternion,
      inner: innerBaseQuaternion,
    },
    materials,
  }
}

export function disposeGyro(scene: Scene, materials: ReturnType<typeof createMaterials>) {
  scene.traverse((object) => {
    if (object instanceof Mesh) {
      object.geometry.dispose()
      if (object.material instanceof ShaderMaterial) object.material.dispose()
    }
  })
  scene.remove(...scene.children)
  for (const material of materials.toonMaterials) material.dispose()
  materials.gradientMap.dispose()
  materials.outline.dispose()
}
