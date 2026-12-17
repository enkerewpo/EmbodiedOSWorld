"""Retained USD scene and read-only Part adapter."""
from pathlib import Path
from tempfile import TemporaryDirectory
from weakref import WeakKeyDictionary, ref
import numpy as np
from pxr import Gf, Sdf, Tf, Usd, UsdGeom, UsdLux, UsdShade, Vt
from .display import NITS
from .ovrtx_scene import MODE, OFFLINE_MODE, row_transform


def _emission_color(color, value):
    """Adapt RGB emission to Part's scalar without losing its authored hue."""
    channel = int(np.argmax(np.abs(color[:3])))
    strength = float(value[channel]/color[channel]) if color[channel] else 0.
    if not np.allclose(np.asarray(color[:3])*strength, value, rtol=1e-5, atol=1e-7):
        strength = float(max(value))
        if strength > 0:
            # Keep the surface as dark as authored, or it would reflect more light than it emits.
            albedo = float(max(color[:3])) or 1.
            color = tuple(float(c)/strength*albedo for c in value) + (color[3],)
            strength /= albedo
    return color, strength


def _attr(prim, name, kind, value):
    prim.CreateAttribute(name, kind).Set(value)


def _transform(prim, matrix):
    attr = prim.GetAttribute('xformOp:transform')
    if not attr:
        attr = UsdGeom.Xformable(prim).AddTransformOp().GetAttr()
    attr.Set(Gf.Matrix4d(np.asarray(matrix).tolist()))


def _material_values(part):
    return (tuple(np.asarray(part.color, dtype=np.float32)), np.float32(part.rough),
            np.float32(part.metal), np.float32(part.emission), part.maps)


def _same_mesh(left, right):
    """Compare final USD values without rounding inputs before procedural work."""
    for index, (a, b) in enumerate(zip(left, right)):
        if a is b:
            continue
        if a is None or b is None:
            return False
        dtype = np.int32 if index == 3 else np.float32
        a, b = np.asarray(a, dtype=dtype), np.asarray(b, dtype=dtype)
        if index == 2:
            # Both sources are top-left UV views; USD stores bottom-left st.
            a, b = a.copy(), b.copy()
            a[:, 1], b[:, 1] = 1 - a[:, 1], 1 - b[:, 1]
        if not np.array_equal(a, b):
            return False
    return True


def _draw_values(part):
    return (part.name, part.geom, part.static, part.glow, part.inward_positive,
            getattr(part, 'glass', False), getattr(part, 'transparent', False), part.cast_shadow if getattr(part, 'shadows', None) is None else part.shadows,
            part.cast_shadow, part.visible_secondary)


class Scene:
    def __init__(self, model, data=None, width=640, height=480, *, environment=True, draws=None, images=None):
        import mujoco as mj
        from .studio import author_parts
        from .lighting import build_lighting, build_display_settings, lights, scene_facts
        if data is None:
            data = mj.MjData(model)
            mj.mj_forward(model, data)
        self._model = ref(model)
        self.width, self.height, self.environment = width, height, environment
        self.stage = build_lighting(model, data, environment_image=None if environment else '.')
        self.display = build_display_settings(model, data)
        from ..scenes.light import get, emission_records
        from .lighting import lamp_records
        control = get(model)
        self._light_revision = control.environment_revision if control is not None else -1
        self._daylight_rig_ready = control is not None and control.state is not None
        self._lamps = lamp_records(model)
        self._emissions = emission_records(model)
        self.layout = scene_facts(model, environment_image='.').get('scene')
        self._directory = TemporaryDirectory(prefix='eow-usd-')
        self.directory = Path(self._directory.name)
        self.cameras = {model.camera(i).name: i for i in range(model.ncam) if model.camera(i).name}
        self.dynamic, self._parts = {}, {}
        self._variants = self.stage.GetPrimAtPath('/World').GetVariantSets().AddVariantSet('renderQuality')
        self._variants.AddVariant('default')
        self._variants.SetVariantSelection('default')
        self._texture_count = self._material_count = 0
        self._materials = {}
        self._image_paths = {}
        self._image_identity = {}
        self._image_arrays = {}
        self._meshes = {}
        self._material_views = {}
        self._variant = None
        sources = lights(self.stage)
        light_list = UsdLux.ListAPI.Apply(self.stage.GetPrimAtPath('/World'))
        light_list.CreateLightListRel().SetTargets([Sdf.Path(source['path']) for source in sources])
        light_list.CreateLightListCacheBehaviorAttr('consumeAndHalt')
        dome = next(light for light in sources if light['type'] == 'DomeLight')
        self.environment_name = Path(dome['inputs:texture:file']).name if environment else None
        self._moving = np.logical_or(model.body_weldid != 0, model.body_mocapid >= 0)
        for body in range(1, model.nbody):
            self._moving[body] |= self._moving[model.body_parentid[body]]
        if draws is None:
            draws, images = author_parts(model)
        self._suspend_notices = False
        self.stage.CreateClassPrim('/_Base')
        self._author(draws, images, data, '/_Base')
        self.stage.GetPrimAtPath('/World').GetSpecializes().AddSpecialize('/_Base')
        self.dynamic = {path.replace('/_Base/', '/World/'): geom for path, geom in self.dynamic.items()}
        self._dynamic_by_variant = {'default': dict(self.dynamic)}
        self._cameras(model)
        self.update(data)
        self._listener = Tf.Notice.Register(Usd.Notice.ObjectsChanged, self._changed, self.stage)

    def _changed(self, notice, sender):
        if self._suspend_notices:
            return
        resynced = list(notice.GetResyncedPaths())
        light_list = UsdLux.ListAPI(self.stage.GetPrimAtPath('/World'))
        known = light_list.GetLightListRel().GetTargets()
        if any(path in known or (self.stage.GetPrimAtPath(path) and
               self.stage.GetPrimAtPath(path).HasAPI(UsdLux.LightAPI)) for path in resynced):
            light_list.InvalidateLightList()
        changed = resynced + list(notice.GetChangedInfoOnlyPaths())
        if any(not str(path).endswith(('xformOp:transform', 'xformOpOrder')) for path in changed):
            self._parts.clear()
            self._meshes.clear()
            self._material_views.clear()

    def _cameras(self, model):
        if self.width < 1 or self.height < 1:
            raise ValueError('USD image dimensions must be positive')
        for index in self.cameras.values():
            camera = UsdGeom.Camera.Define(self.stage, f'/World/Camera_{index}')
            camera.CreateProjectionAttr('perspective')
            camera.CreateVerticalApertureAttr(20.)
            camera.CreateHorizontalApertureAttr(20. * self.width / self.height)
            camera.CreateFocalLengthAttr(20. / (2 * np.tan(np.deg2rad(model.cam_fovy[index]) / 2)))
            camera.CreateFStopAttr(0.)
            camera.CreateClippingRangeAttr(Gf.Vec2f(model.stat.extent * model.vis.map.znear,
                                                   model.stat.extent * model.vis.map.zfar))
            for name, kind, value in (
                ('exposure:fStop', Sdf.ValueTypeNames.Float, 1.),
                ('exposure:time', Sdf.ValueTypeNames.Float, 1.),
                ('exposure:iso', Sdf.ValueTypeNames.Float, 100.),
                ('omni:rtx:post:tonemap:operator', Sdf.ValueTypeNames.Token, 'raw'),
                ('omni:rtx:autoExposure:enabled', Sdf.ValueTypeNames.Bool, False),
            ):
                _attr(camera.GetPrim(), name, kind, value)

    def _author(self, draws, images, data, root, baseline=()):
        from PIL import Image
        from ..scenes.cycles_materials import author_geometry
        textures = {}
        from hashlib import sha256
        for key, pixels in images.items():
            known = self._image_identity.get(id(pixels))
            if known is not None and known[0] is pixels and not pixels.flags.writeable:
                textures[key] = known[1]
                continue
            pixels = np.ascontiguousarray(pixels)
            fingerprint = (pixels.shape, pixels.dtype.str, sha256(memoryview(pixels)).digest())
            path = self._image_paths.get(fingerprint)
            if path is None:
                path = self.directory / f'Texture_{self._texture_count}.tif'
                self._texture_count += 1
                # Uncompressed TIFF keeps exact RGB(A) bytes without PNG encode/decode work.
                Image.fromarray(pixels).save(path, compression='raw')
                cached = pixels.copy() if pixels.flags.writeable else pixels
                cached.flags.writeable = False
                self._image_arrays[(str(path), path.stat().st_mtime_ns)] = cached
                self._image_identity[id(cached)] = (cached, path)
                self._image_paths[fingerprint] = path
            if not pixels.flags.writeable:
                self._image_identity[id(pixels)] = (pixels, path)
            textures[key] = path
        todo = []
        for index, part in enumerate(draws):
            positions, _, _, faces = part.mesh
            if not len(positions) or not len(faces):
                if index < len(baseline):
                    self.stage.OverridePrim(f'{root}/Mesh_{index}').SetActive(False)
                continue
            previous = baseline[index] if index < len(baseline) else None
            if previous is not None and not self.stage.GetPrimAtPath(f'/_Base/Mesh_{index}'):
                previous = None
            same_mesh = previous is not None and _same_mesh(part.mesh, previous.mesh)
            texture_paths = tuple(sorted((role, str(textures.get(key, key))) for role, key in part.maps.items()))
            same_material = (previous is not None and _material_values(part) == _material_values(previous)
                             and texture_paths == previous._usd_texture_paths)
            same_draw = previous is not None and _draw_values(part) == _draw_values(previous)
            path = f'{root}/Mesh_{index}'
            if part.geom is not None and self._moving[self._model().geom_bodyid[part.geom]]:
                self.dynamic[path] = part.geom
            if same_mesh and same_material and same_draw and self._variant != 'cycles':
                continue
            todo.append((index, part, previous, texture_paths, same_mesh, same_material, same_draw))
        # One change for all new prims: the stage is composed again after each change.
        layer, edit = self.stage.GetRootLayer(), self.stage.GetEditTarget()
        binding = Sdf.TokenListOp.Create(prependedItems=['MaterialBindingAPI'])
        with Sdf.ChangeBlock():
            for index, _, _, _, _, same_material, _ in todo:
                spec = Sdf.CreatePrimInLayer(layer, edit.MapToSpecPath(f'{root}/Mesh_{index}'))
                spec.specifier, spec.typeName = Sdf.SpecifierDef, 'Mesh'
                if not same_material or self._variant == 'cycles':
                    spec.SetInfo('apiSchemas', binding)
        for index, part, previous, texture_paths, same_mesh, same_material, same_draw in todo:
            positions, normals, uv, faces = part.mesh
            path = f'{root}/Mesh_{index}'
            signature = ('cycles' if self._variant == 'cycles' else 'preview',
                         part.name if self._variant == 'cycles' else '',
                         tuple(map(float, np.asarray(part.color, dtype=np.float32))),
                         float(np.float32(part.rough)), float(np.float32(part.metal)),
                         float(np.float32(part.emission)),
                         texture_paths)
            material = None
            if not same_material or self._variant == 'cycles':
                if signature not in self._materials:
                    self._materials[signature] = self._material(part, textures, images)
                material = self._materials[signature]
            mesh = UsdGeom.Mesh(self.stage.GetPrimAtPath(path))
            if not same_mesh:
                mesh.CreateSubdivisionSchemeAttr('none')
                mesh.CreateDoubleSidedAttr(True)
                mesh.CreatePointsAttr(Vt.Vec3fArray.FromNumpy(np.asarray(positions, dtype=np.float32)))
                mesh.CreateFaceVertexCountsAttr(Vt.IntArray.FromNumpy(np.full(len(faces), 3, dtype=np.int32)))
                mesh.CreateFaceVertexIndicesAttr(Vt.IntArray.FromNumpy(np.asarray(faces, dtype=np.int32).ravel()))
                if normals is not None:
                    mesh.CreateNormalsAttr(Vt.Vec3fArray.FromNumpy(np.asarray(normals, dtype=np.float32)))
                    mesh.SetNormalsInterpolation('vertex')
                elif previous is not None:
                    mesh.GetNormalsAttr().Block()
                if uv is not None:
                    st = np.array(uv, dtype=np.float32, copy=True)
                    st[:, 1] = 1 - st[:, 1]
                    UsdGeom.PrimvarsAPI(mesh).CreatePrimvar('st', Sdf.ValueTypeNames.TexCoord2fArray,
                                                         'vertex').Set(Vt.Vec2fArray.FromNumpy(st))
                elif previous is not None:
                    UsdGeom.PrimvarsAPI(mesh).CreatePrimvar('st', Sdf.ValueTypeNames.TexCoord2fArray, 'vertex').GetAttr().Block()
                mesh.CreateExtentAttr(Vt.Vec3fArray.FromNumpy(np.asarray(
                    [np.min(positions, axis=0), np.max(positions, axis=0)], dtype=np.float32)))
            prim = mesh.GetPrim()
            if material is not None:
                UsdShade.MaterialBindingAPI(prim).Bind(material)
            if self._variant == 'cycles':
                author_geometry(mesh, part)
            if not same_draw:
                prim.SetCustomDataByKey('eow', dict(
                    name=part.name, geom=-1 if part.geom is None else int(part.geom),
                    static=bool(part.static), glow=float(part.glow), inwardPositive=bool(part.inward_positive),
                    castShadow=bool(part.cast_shadow), visibleSecondary=bool(part.visible_secondary),
                    glass=bool(getattr(part, 'glass', False)), transparent=bool(getattr(part, 'transparent', False)),
                    shadows=bool(part.cast_shadow if getattr(part, 'shadows', None) is None else part.shadows)))
                if previous is not None or (not part.cast_shadow and part.color[3] >= .999):
                    _attr(prim, 'primvars:doNotCastShadows', Sdf.ValueTypeNames.Bool, not part.cast_shadow and part.color[3] >= .999)
                if previous is not None or not part.visible_secondary:
                    _attr(prim, 'primvars:invisibleToSecondaryRays', Sdf.ValueTypeNames.Bool, not part.visible_secondary)
                transform = np.eye(4) if part.geom is None else row_transform(data.geom_xpos[part.geom], data.geom_xmat[part.geom])
                _transform(prim, transform)

    def _material(self, part, textures, images):
        material = UsdShade.Material.Define(self.stage, f'/Materials/Material_{self._material_count}')
        self._material_count += 1
        base = str(material.GetPath())
        surface = UsdShade.Shader.Define(self.stage, base + '/Surface')
        surface.CreateIdAttr('UsdPreviewSurface')
        for name, kind, value in (
            ('diffuseColor', Sdf.ValueTypeNames.Color3f, Gf.Vec3f(*map(float, part.color[:3]))),
            ('opacity', Sdf.ValueTypeNames.Float, float(part.color[3])),
            ('roughness', Sdf.ValueTypeNames.Float, float(part.rough)),
            ('metallic', Sdf.ValueTypeNames.Float, float(part.metal)),
        ):
            surface.CreateInput(name, kind).Set(value)
        if part.emission > 0:
            surface.CreateInput('emissiveColor', Sdf.ValueTypeNames.Color3f).Set(
                Gf.Vec3f(*map(float, np.asarray(part.color[:3]) * part.emission)))
        material.CreateSurfaceOutput().ConnectToSource(surface.CreateOutput('surface', Sdf.ValueTypeNames.Token))
        if part.maps:
            reader = UsdShade.Shader.Define(self.stage, base + '/UV')
            reader.CreateIdAttr('UsdPrimvarReader_float2')
            reader.CreateInput('varname', Sdf.ValueTypeNames.Token).Set('st')
            uv = reader.CreateOutput('result', Sdf.ValueTypeNames.Float2)
        for role, (name, kind) in {
            'color': ('diffuseColor', Sdf.ValueTypeNames.Color3f),
            'normal': ('normal', Sdf.ValueTypeNames.Normal3f),
            'roughness': ('roughness', Sdf.ValueTypeNames.Float),
            'metallic': ('metallic', Sdf.ValueTypeNames.Float),
            'occlusion': ('occlusion', Sdf.ValueTypeNames.Float),
            'emissive': ('emissiveColor', Sdf.ValueTypeNames.Color3f),
        }.items():
            packed = {'roughness': 'g', 'metallic': 'b', 'occlusion': 'r'}.get(role)
            if role in part.maps:
                map_role, channel = role, 'rgb' if role in ('color', 'normal', 'emissive') else 'r'
            elif packed and 'orm' in part.maps:
                map_role, channel = 'orm', packed
            else:
                continue
            if part.maps[map_role] not in textures:
                _attr(material.GetPrim(), 'eow:map:' + map_role, Sdf.ValueTypeNames.String, str(part.maps[map_role]))
                continue
            texture = UsdShade.Shader.Define(self.stage, base + '/' + role)
            texture.CreateIdAttr('UsdUVTexture')
            texture.CreateInput('file', Sdf.ValueTypeNames.Asset).Set(Sdf.AssetPath(str(textures[part.maps[map_role]])))
            texture.CreateInput('sourceColorSpace', Sdf.ValueTypeNames.Token).Set('sRGB' if role == 'color' else 'raw')
            for axis in ('S', 'T'):
                texture.CreateInput('wrap' + axis, Sdf.ValueTypeNames.Token).Set('repeat')
            texture.CreateInput('st', Sdf.ValueTypeNames.Float2).ConnectToSource(uv)
            scale = (part.color if role == 'color' else (2., 2., 2., 1.) if role == 'normal'
                     else (part.emission, part.emission, part.emission, 1.) if role == 'emissive' else None)
            if scale is not None:
                texture.CreateInput('scale', Sdf.ValueTypeNames.Float4).Set(Gf.Vec4f(*map(float, scale)))
            if role == 'normal':
                texture.CreateInput('bias', Sdf.ValueTypeNames.Float4).Set(Gf.Vec4f(-1., -1., -1., 0.))
            output = texture.CreateOutput(channel, Sdf.ValueTypeNames.Float3 if channel == 'rgb' else Sdf.ValueTypeNames.Float)
            surface.CreateInput(name, kind).ConnectToSource(output)
            key = part.maps[map_role]
            _attr(texture.GetPrim(), 'eow:mapKey', Sdf.ValueTypeNames.Int if isinstance(key, int) else Sdf.ValueTypeNames.String, key)
        if self._variant == 'cycles':
            from ..scenes.cycles_materials import author_material
            author_material(self.stage, material, part, images, scene=self.layout, texture_paths=textures)
        return material

    def has_variant(self, name):
        return name in self._variants.GetVariantNames()

    def _select(self, name):
        if self._variants.GetVariantSelection() == name:
            return
        suspended = self._suspend_notices
        self._suspend_notices = True
        try:
            self._variants.SetVariantSelection(name)
        finally:
            self._suspend_notices = suspended

    def add_variant(self, name, draws, images):
        import mujoco as mj
        if self.has_variant(name):
            return
        previous = self._variants.GetVariantSelection()
        baseline, _ = self.parts()
        data = mj.MjData(self._model())
        mj.mj_forward(self._model(), data)
        self._suspend_notices = True
        self._variants.AddVariant(name)
        self._select(name)
        self._variant = name
        base_dynamic = self.dynamic
        self.dynamic = {}
        try:
            with self._variants.GetVariantEditContext():
                self._author(draws, images, data, '/World', baseline)
                # One change for all of them: the stage is composed again after each change.
                layer, edit = self.stage.GetRootLayer(), self.stage.GetEditTarget()
                with Sdf.ChangeBlock():
                    for index in range(len(draws), len(baseline)):
                        Sdf.CreatePrimInLayer(layer, edit.MapToSpecPath(f'/World/Mesh_{index}')).active = False
            self._dynamic_by_variant[name] = dict(self.dynamic)
        finally:
            self.dynamic = base_dynamic
            self._variant = None
            self._select(previous)
            self._suspend_notices = False

    def mesh(self, index, variant=None):
        self._select(variant or 'default')
        return UsdGeom.Mesh(self.stage.GetPrimAtPath(f'/World/Mesh_{index}'))

    def material(self, index, variant=None):
        return UsdShade.MaterialBindingAPI(self.mesh(index, variant)).ComputeBoundMaterial()[0]

    def parts(self, variant=None):
        from copy import copy
        self._select(variant or 'default')
        if variant not in self._parts:
            self._parts[variant] = read_parts(self.stage, image_cache=self._image_arrays, mesh_cache=self._meshes, material_cache=self._material_views)
            for part in self._parts[variant][0]:
                for array in part.mesh:
                    if array is not None:
                        array.flags.writeable = False
            for image in self._parts[variant][1].values():
                image.flags.writeable = False
        originals, images = self._parts[variant]
        draws = []
        for original in originals:
            part = copy(original)
            part.maps = dict(original.maps)
            draws.append(part)
        return draws, dict(images)

    def update(self, data):
        self._update_light(data)
        selection = self._variants.GetVariantSelection()
        with self._variants.GetVariantEditContext():
            for path, geom in self._dynamic_by_variant[selection].items():
                _transform(self.stage.GetPrimAtPath(path), row_transform(data.geom_xpos[geom], data.geom_xmat[geom]))
        for index in self.cameras.values():
            _transform(self.stage.GetPrimAtPath(f'/World/Camera_{index}'), row_transform(data.cam_xpos[index], data.cam_xmat[index]))

    def _update_light(self, data):
        from ..scenes.light import get
        from .lighting import build_lighting, build_display_settings, lights, update_lamps
        model = self._model()
        control = get(model)
        if control is None or control.state is None:
            return
        self._suspend_notices = True
        try:
            if control.environment_revision != self._light_revision:
                if not getattr(self, '_daylight_rig_ready', False):
                    rig = build_lighting(model, data)
                    sources = lights(rig)
                    paths = {source['path'] for source in sources}
                    for previous in lights(self.stage):
                        if previous['path'] not in paths:
                            self.stage.RemovePrim(previous['path'])
                    self._lamp_list_ready = False
                    for source in sources:
                        path = source['path']
                        Sdf.CopySpec(rig.GetRootLayer(), path, self.stage.GetRootLayer(), path)
                    self._daylight_rig_ready = True
                else:
                    dome = UsdLux.DomeLight(self.stage.GetPrimAtPath('/World/Environment'))
                    dome.GetTextureFileAttr().Set(Sdf.AssetPath(control.environment['sky_file']))
                self._light_revision = control.environment_revision
            # Update continuous direct sunlight without reconstructing the rig.
            from .ovrtx_scene import light_transform
            env = control.environment
            sun = UsdLux.DistantLight(self.stage.GetPrimAtPath('/World/Light_0'))
            sun.GetIntensityAttr().Set(env['sun_power'] / np.pi)
            sun.GetColorAttr().Set(Gf.Vec3f(*env['sun_color']))
            _transform(sun.GetPrim(), light_transform((0., 0., 0.), env['sun']))
            self.display.update(build_display_settings(model, data))
            update_lamps(self.stage, model, data, self._lamps, env)
            self._update_lamp_surfaces(data, env)
            cache = UsdLux.ListAPI.Apply(self.stage.GetPrimAtPath('/World'))
            if not getattr(self, '_lamp_list_ready', False):
                targets = [p.GetPath() for p in self.stage.Traverse() if p.HasAPI(UsdLux.LightAPI)]
                cache.CreateLightListRel().SetTargets(targets)
                cache.CreateLightListCacheBehaviorAttr('consumeAndHalt')
                self._lamp_list_ready = True
        finally:
            self._suspend_notices = False

    def _update_lamp_surfaces(self, data, enabled):
        """Give physical lamp faces isolated materials and switch their emission."""
        model = self._model()
        from ..scenes.light import lamp_name
        environment = enabled if isinstance(enabled, dict) else {"lamps": enabled}
        enabled = environment['lamps']
        overrides = environment.get('lamp_overrides', {})
        states = {}
        for index, record in enumerate(self._lamps):
            joint = record.get('joint')
            on = bool(data.qpos[model.joint(joint).qposadr[0]] > 0) if joint else bool(overrides.get(lamp_name(record, index), enabled))
            for name in (record.get('geom'), record.get('glass_geom')):
                if name:
                    states[model.geom(name).id] = on
        colors = {model.geom(record['geom']).id: Gf.Vec3f(*record['color'])
                  for record in self._emissions}
        diffuse_overrides = {model.geom(record['geom']).id: record['diffuse']
                             for record in self._emissions if record.get('diffuse') is not None}
        states.update({model.geom(record['geom']).id: bool(overrides.get(record['geom'], enabled))
                       for record in self._emissions})
        signature = (tuple(sorted(states.items())), tuple(self._variants.GetVariantNames()))
        if not states or signature == getattr(self, '_lamp_surface_signature', None):
            return
        self._lamp_surface_signature = signature
        selection = self._variants.GetVariantSelection()
        cache = getattr(self, '_lamp_materials', {})
        self._lamp_materials = cache
        rebound = False
        try:
            for variant in self._variants.GetVariantNames():
                self._variants.SetVariantSelection(variant)
                if variant not in cache:
                    entries = []
                    # Finishes glow in units of 300 cd/m2. Other variants copy the converted values.
                    glow = 300/NITS if variant == 'default' else 1.
                    screens = {}
                    with self._variants.GetVariantEditContext():
                        for prim in self.stage.Traverse():
                            if not prim.IsA(UsdGeom.Mesh):
                                continue
                            geom = (prim.GetCustomDataByKey('eow') or {}).get('geom')
                            if geom not in states:
                                bound = UsdShade.MaterialBindingAPI(prim).ComputeBoundMaterial()[0]
                                surface = UsdShade.Shader(self.stage.GetPrimAtPath(f'{bound.GetPath()}/Surface')) if bound else None
                                emission = surface and surface.GetInput('emissiveColor')
                                if emission and emission.HasConnectedSource():
                                    emission = UsdShade.Shader(emission.GetConnectedSource()[0].GetPrim()).GetInput('scale')
                                if emission:
                                    screens[str(emission.GetAttr().GetPath())] = emission
                                continue
                            original = UsdShade.MaterialBindingAPI(prim).ComputeBoundMaterial()[0]
                            if not original:
                                continue
                            path = f'/Materials/Lamp_{self._material_count}'
                            self._material_count += 1
                            material = UsdShade.Material.Define(self.stage, path)
                            material.GetPrim().GetReferences().AddInternalReference(original.GetPath())
                            surface = UsdShade.Shader(self.stage.GetPrimAtPath(path + '/Surface'))
                            if geom in diffuse_overrides:
                                surface.CreateInput('diffuseColor', Sdf.ValueTypeNames.Color3f).Set(
                                    Gf.Vec3f(*diffuse_overrides[geom]))
                                surface.CreateInput('opacity', Sdf.ValueTypeNames.Float).Set(1.)
                                surface.CreateInput('roughness', Sdf.ValueTypeNames.Float).Set(.24)
                            emission = surface.GetInput('emissiveColor')
                            value = emission.Get() if emission else None
                            # Current block lamps have plain emitting finishes. Keep
                            # arbitrary textured emitters intact until their scale is supported.
                            if emission and emission.HasConnectedSource():
                                continue
                            emission = surface.CreateInput('emissiveColor', Sdf.ValueTypeNames.Color3f)
                            entries.append((geom, emission, colors.get(geom, (value or Gf.Vec3f(0.))*glow)))
                            UsdShade.MaterialBindingAPI.Apply(prim).Bind(material)
                            rebound = True
                        if glow != 1.:
                            for emission in screens.values():
                                value = emission.Get()
                                emission.Set(type(value)(*[v*glow for v in value[:3]], *value[3:]))
                                rebound = True
                    cache[variant] = entries
                updates = {}
                with self._variants.GetVariantEditContext():
                    for geom, emission, original in cache[variant]:
                        value = original if states[geom] else Gf.Vec3f(0.)
                        if emission.Get() != value:
                            emission.Set(value)
                            surface = UsdShade.Shader(emission.GetPrim())
                            color = tuple(surface.GetInput('diffuseColor').Get()) + (
                                float(surface.GetInput('opacity').Get()),)
                            updates[geom] = _emission_color(color, value)
                            self._material_views.pop(str(surface.GetPath().GetParentPath()), None)
                if updates and not rebound:
                    for key, (parts, _) in self._parts.items():
                        if (key or 'default') == variant:
                            for part in parts:
                                if part.geom in updates:
                                    part.color, part.emission_strength = updates[part.geom]
        finally:
            self._variants.SetVariantSelection(selection)
        if rebound:
            self._parts.clear()
            self._material_views.clear()

    def export(self, path, *, mode=MODE):
        from io import StringIO
        from shutil import copyfile
        from pxr import UsdLux
        from .lighting import lights
        from .ibl import _radiance
        from .ovrtx_scene import _products, _write_hdr
        if mode not in (MODE, OFFLINE_MODE):
            raise ValueError(f'Unknown OVRTX mode: {mode}')
        if not self.cameras:
            raise ValueError('OVRTX requires at least one named camera')
        self._select('default')
        if not any(prim.IsA(UsdGeom.Mesh) for prim in Usd.PrimRange(self.stage.GetPrimAtPath('/World'))):
            raise ValueError('OVRTX requires renderable triangle geometry')
        path = Path(path)
        stage = Usd.Stage.CreateInMemory()
        self._select('default')
        stage.GetRootLayer().TransferContent(self.stage.Flatten())
        stage.RemovePrim('/_Base')
        for prim in stage.Traverse():
            if prim.IsA(UsdShade.Shader):
                file = prim.GetAttribute('inputs:file')
                if file and file.Get():
                    source = Path(file.Get().path)
                    if source.is_file():
                        destination = path.parent / source.name
                        if source != destination:
                            copyfile(source, destination)
                        file.Set(Sdf.AssetPath(source.name))
        excludes = [str(prim.GetPath()) for prim in stage.Traverse() if prim.IsA(UsdGeom.Mesh)
                    and prim.GetCustomDataByKey('eow:castShadow') is False]
        for source in lights(stage):
            prim = stage.GetPrimAtPath(source['path'])
            if source['type'] == 'DomeLight':
                if self.environment:
                    _write_hdr(path.parent / 'Environment.hdr', np.minimum(
                        _radiance(Path(source['inputs:texture:file'])), self.display['environment_clamp']))
                prim.GetAttribute('inputs:intensity').Set(source['inputs:intensity'] if self.environment else 0.)
                prim.GetAttribute('inputs:texture:file').Set(Sdf.AssetPath('Environment.hdr' if self.environment else ''))
                _attr(prim, 'visibleInPrimaryRay', Sdf.ValueTypeNames.Bool, self.display['visible_background'])
            else:
                matrix = np.asarray(source['xformOp:transform'])
                matrix[2, :3] /= np.linalg.norm(matrix[2, :3])
                _transform(prim, matrix)
            if source.get('inputs:shaping:ies:file'):
                prim.AddAppliedSchema('PhysicalLightIlluminantAPI')
                prim.GetAttribute('inputs:intensity').Set(source['inputs:intensity'] * 2**source.get('inputs:exposure', 0.))
                prim.GetAttribute('inputs:exposure').Set(0.)
            if excludes:
                link = UsdLux.LightAPI(prim).GetShadowLinkCollectionAPI()
                link.CreateIncludeRootAttr(True)
                link.CreateExcludesRel().SetTargets([Sdf.Path(p) for p in excludes])
        out = StringIO()
        _products(out, self.cameras, self.width, self.height, mode)
        layer = Sdf.Layer.CreateAnonymous()
        layer.ImportFromString('#usda 1.0\n' + out.getvalue())
        Sdf.CopySpec(layer, '/Render', stage.GetRootLayer(), '/Render')
        stage.GetRootLayer().Export(str(path))
        return self.cameras, {p: g for p, g in self.dynamic.items() if p.startswith('/World/')}, self.environment_name


def read_parts(stage, root='/World', image_cache=None, mesh_cache=None, material_cache=None):
    from PIL import Image
    from .studio import Part

    draws, images, materials = [], {}, {}
    image_cache = {} if image_cache is None else image_cache
    mesh_cache = {} if mesh_cache is None else mesh_cache
    material_cache = {} if material_cache is None else material_cache
    for prim in Usd.PrimRange(stage.GetPrimAtPath(root)):
        if not prim.IsA(UsdGeom.Mesh):
            continue
        mesh = UsdGeom.Mesh(prim)
        material, _ = UsdShade.MaterialBindingAPI(prim).ComputeBoundMaterial()
        key = str(material.GetPath())
        if key not in materials and key in material_cache:
            materials[key], cached_images = material_cache[key]
            images.update(cached_images)
        if key not in materials:
            surface = UsdShade.Shader(stage.GetPrimAtPath(key + '/Surface'))
            color = tuple(surface.GetInput('diffuseColor').Get()) + (float(surface.GetInput('opacity').Get()),)
            maps = {attr.GetName().split(':')[-1]: attr.Get() for attr in material.GetPrim().GetAttributes()
                    if attr.GetName().startswith('eow:map:')}
            asset_paths = {role: str(value) for role, value in maps.items()}
            for role, input_name in {
                'color': 'diffuseColor', 'normal': 'normal', 'roughness': 'roughness',
                'metallic': 'metallic', 'occlusion': 'occlusion', 'emissive': 'emissiveColor',
            }.items():
                port = surface.GetInput(input_name)
                connection = port.GetConnectedSource() if port else None
                if not connection:
                    continue
                source, channel, _ = connection
                shader = UsdShade.Shader(source.GetPrim())
                if shader.GetIdAttr().Get() != 'UsdUVTexture':
                    raise ValueError(f'Unsupported texture shader at {shader.GetPath()}')
                file = shader.GetInput('file').Get()
                image_key = shader.GetPrim().GetAttribute('eow:mapKey').Get()
                if image_key is None:
                    image_key = file.resolvedPath or file.path
                if image_key not in images:
                    path = Path(file.resolvedPath or file.path)
                    cache_key = (str(path), path.stat().st_mtime_ns)
                    if cache_key not in image_cache:
                        image_cache[cache_key] = np.asarray(Image.open(path)).copy()
                    images[image_key] = image_cache[cache_key]
                packed = {'roughness': 'g', 'metallic': 'b', 'occlusion': 'r'}
                if channel == packed.get(role) and (role in ('roughness', 'metallic') or any(
                    surface.GetInput(name).HasConnectedSource() and
                    surface.GetInput(name).GetConnectedSource()[1] == component and
                    UsdShade.Shader(surface.GetInput(name).GetConnectedSource()[0].GetPrim()).GetInput('file').Get() == file
                    for name, component in (('roughness', 'g'), ('metallic', 'b')))):
                    role = 'orm'
                maps[role] = image_key
                asset_paths[role] = file.resolvedPath or file.path
            emission = surface.GetInput('emissiveColor')
            strength = 0.
            if emission:
                if emission.HasConnectedSource():
                    shader, _, _ = emission.GetConnectedSource()
                    scale = UsdShade.Shader(shader.GetPrim()).GetInput('scale').Get()
                    strength = float(max(scale[:3])) if scale else 1.  # The picture carries the hue.
                else:
                    value = emission.Get()
                    color, strength = _emission_color(color, value)
            materials[key] = (color, float(surface.GetInput('roughness').Get()), float(surface.GetInput('metallic').Get()), maps, tuple(sorted(asset_paths.items())), strength)
            material_cache[key] = (materials[key], {name: images[name] for name in maps.values() if name in images})
        st = UsdGeom.PrimvarsAPI(prim).GetPrimvar('st')
        attributes = [mesh.GetPointsAttr(), mesh.GetNormalsAttr(), mesh.GetFaceVertexIndicesAttr()]
        if st:
            attributes.append(st.GetAttr())
        mesh_key = tuple(tuple((spec.layer.identifier, str(spec.path)) for spec in attr.GetPropertyStack())
                         for attr in attributes)
        if mesh_key not in mesh_cache:
            points = np.asarray(mesh.GetPointsAttr().Get())
            normals_value = mesh.GetNormalsAttr().Get()
            normals = None if normals_value is None else np.asarray(normals_value)
            st_value = st.Get() if st else None
            uv = np.array(st_value, dtype=np.float32, copy=True) if st_value is not None else None
            if uv is not None:
                uv[:, 1] = 1 - uv[:, 1]
            faces = np.asarray(mesh.GetFaceVertexIndicesAttr().Get()).reshape(-1, 3)
            mesh_cache[mesh_key] = (points, normals, uv, faces)
        points, normals, uv, faces = mesh_cache[mesh_key]
        color, rough, metal, maps, asset_paths, strength = materials[key]
        metadata = prim.GetCustomDataByKey('eow')
        geom = metadata['geom']
        part = Part(metadata['name'], (points, normals, uv, faces),
                        color, rough, metal, dict(maps), None if geom == -1 else geom,
                        metadata['static'], metadata['glow'], metadata['inwardPositive'])
        part.emission_strength = strength
        part._usd_texture_paths = asset_paths
        for field, attr in ( ('shadow_enabled','castShadow'), ('secondary_visible','visibleSecondary'),
                            ('glass','glass'), ('transparent','transparent'), ('shadows','shadows')):
            value = metadata.get(attr)
            if value is not None:
                setattr(part, field, value)
        draws.append(part)
    return draws, images


_scenes = WeakKeyDictionary()


def cached_scene(model):
    """Return an existing stage without authoring or changing it."""
    return _scenes.get(model)


def scene(model, data=None, draws=None, images=None):
    """Seed a new stage with transient authoring results; retain existing edits.

    Supplied draws/images are consumed only on a cache miss. They are never
    retained as a parallel visual source or applied over an existing stage.
    """
    if model not in _scenes:
        if (draws is None) != (images is None):
            raise ValueError('Initial draws and images must be supplied together')
        _scenes[model] = Scene(model, data, draws=draws, images=images)
    return _scenes[model]
