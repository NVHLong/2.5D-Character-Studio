"""Portable M2-03G surface pass. Coordinates are pixel centres in the cropped pose."""
import cv2
import numpy as np
from PIL import Image

cv2.setNumThreads(2)


def neighbors(bones, name):
    # The thigh roots rotate independently, but both meet the pelvis.
    for b in bones:
        parent = b["parent"] or ("torso" if b["name"].endswith("_thigh") else None)
        if parent and name in (parent, b["name"]):
            yield (parent if name == b["name"] else b["name"]), np.array(b["pivot"])


def knee(name,other):
    return {name.split("_")[-1],other.split("_")[-1]}=={"thigh","shin"}


def prepare(a, labels, bones, index, out, flat):
    """Keep original masks disjoint. Paint an independent, rear-only support."""
    b = bones[index]
    name = b["name"]
    mask = labels == index+1
    native = np.where(mask[...,None],a,0)
    Image.fromarray(native).save(out/"layers"/(name+".png"),compress_level=2)
    b["pixels"] = int(mask.sum())
    patch = np.zeros_like(native)
    h,w = mask.shape
    links = list(neighbors(bones,name))
    donors = mask & (a[:,:,3]>245)
    if donors.any():
        # G nearest/fill: propagate only opaque texels belonging to this bone.
        d, ids = cv2.distanceTransformWithLabels((~donors).astype("uint8"),
                  cv2.DIST_L2,5,labelType=cv2.DIST_LABEL_PIXEL)
        guide = cv2.GaussianBlur(a[donors,:3][ids-1],(5,5),1.1)
        if flat:
            edge = mask & (a[:,:,3]<245) & (d<=4) & (a[:,:,:3].min(2)>160)
            edge &= guide.max(2)<160
            native[edge,:3] = guide[edge]
        yy,xx = np.ogrid[:h,:w]
        for other, joint in links:
            j = next(k for k,v in enumerate(bones) if v["name"]==other)
            # Do not extrapolate into background or across an unrelated contact.
            r = h*(.115 if "torso" in (name,other) else .078)
            if knee(name,other):
                r = h*.19
            region = (labels==j+1)&(a[:,:,3]>245)&(d<=h*.025)
            region &= (xx-joint[0])**2+(yy-joint[1])**2<r*r
            patch[region,:3] = guide[region]
            patch[region,3] = np.uint8(255*np.clip((h*.025-d[region])/3,0,1))
    Image.fromarray(patch).save(out/"patches"/(name+".png"),compress_level=2)
    b["patch_pixels"] = int(np.count_nonzero(patch[:,:,3]))
    if not mask.any():
        return None

    # Regular UV grid, with a short transition to each linked bone at a joint.
    x,y,ww,hh = cv2.boundingRect((mask | (patch[:,:,3]>0)).astype("uint8"))
    pitch = max(9,h//36)
    nx,ny = max(2,(ww+5)//pitch+1),max(2,(hh+5)//pitch+1)
    u,v = np.meshgrid(np.linspace(x-2,x+ww+1,nx+1),np.linspace(y-2,y+hh+1,ny+1))
    uv = np.column_stack((u.ravel(),v.ravel()))
    ids = np.arange(len(uv)).reshape(ny+1,nx+1)[:-1,:-1].ravel()
    tri = np.vstack([ids[:,None]+[0,1,nx+2],ids[:,None]+[0,nx+2,nx+1]])
    weights = {}
    for other,joint in links:
        radius = h*(.095 if "torso" in (name,other) else .069)
        t = np.clip(1-np.linalg.norm(uv-joint,axis=1)/radius,0,1)
        if knee(name,other):
            # A skirt can extend much farther sideways than the knee. Share
            # the hinge along the whole cut, fading along the leg axis.
            shin = next(b for b in bones if b["name"] in (name,other) and b["name"].endswith("shin"))
            axis = np.array(shin["tip"])-joint
            axis /= max(np.linalg.norm(axis),1.)
            t = np.clip(1-np.abs((uv-joint)@axis)/(.095*h),0,1)
        weights[other] = .5*t*t*(3-2*t)
    total = sum(weights.values())
    for key in weights:
        weights[key] /= np.maximum(1,total*2)
    weights[name] = 1-sum(weights.values())
    b["mesh"] = dict(uv_px=uv.tolist(),triangles=tri.tolist(),
                     weights={k:v.tolist() for k,v in weights.items()})
    # Remap both premultiplied textures with the very same UV coordinates.
    textures = []
    for tex in (native,patch):
        p = tex[y:y+hh,x:x+ww].astype("float32")/255
        p[:,:,:3] *= p[:,:,3:]
        textures.append(p)
    return name,uv,tri,weights,textures,np.array([x,y],np.float32)


def areas(points,tri):
    a,b,c = points[tri].transpose(1,0,2)
    u,v = b-a,c-a
    return u[:,0]*v[:,1]-v[:,0]*u[:,1]


def deform(layer, transforms):
    name,uv,tri,weights,textures,origin = layer
    def pose(key):
        mat = transforms[key]
        return uv@mat[:2,:2].T+mat[:2,2]
    rigid = pose(name)
    dst = sum(pose(k)*v[:,None] for k,v in weights.items())
    base = areas(uv,tri)
    damping = 1.
    while np.any(areas(dst,tri)<.25*base):
        dst = (dst+rigid)*.5
        damping *= .5
    return dst,damping


def raster(layer,dst):
    # M2-03G continuous UV sampling, localized to each layer for portable CPU.
    _,uv,tri,_,textures,origin = layer
    lo = np.floor(dst.min(0)).astype(int)-1
    w,h = np.ceil(dst.max(0)).astype(int)-lo+2
    dst = (dst-lo).astype("float32")
    src = uv.astype("float32")-origin
    maps = np.full((h,w,2),-10,np.float32)
    for face in tri:
        p = dst[face]
        x,y,tw,th = cv2.boundingRect(p)
        box = np.rint((p-[x,y])*256).astype("int32")
        region = cv2.fillConvexPoly(np.zeros((th+1,tw+1),"uint8"),box,1,shift=8)
        v,u = np.where(region)
        coords = np.stack([x+u,y+v],axis=1).astype("float32")
        maps[y+v,x+u] = cv2.transform(coords[None],cv2.getAffineTransform(p,src[face]))[0]
    return lo,[cv2.remap(tex,maps,None,cv2.INTER_LINEAR) for tex in textures]


def compose(layers,transforms,size,pad,cache):
    canvas = np.zeros((size[1],size[0],4),np.float32)
    rendered = []
    damped = {}
    for layer in layers:
        name = layer[0]
        dst,scale = deform(layer,transforms)
        if scale<1:
            damped[name] = scale
        if name not in cache or not np.array_equal(cache[name][0],dst):
            cache[name] = dst,raster(layer,dst)
        rendered.append(cache[name][1])
    # Composite native pixels first. A support can only show through missing alpha.
    support = np.zeros_like(canvas)
    for lo,textures in rendered:
        x,y = lo+pad
        h,w = textures[0].shape[:2]
        i,j = max(0,-x),max(0,-y)
        u,v = min(w,size[0]-x),min(h,size[1]-y)
        if i>=u or j>=v:
            continue
        for target,tex in zip((canvas,support),textures):
            tile = target[y+j:y+v,x+i:x+u]
            src = tex[j:v,i:u]
            tile *= 1-src[:,:,3:]
            tile += src
    # G seam guard. Allow a wider bridge only between opposing edges.
    # Fade open ends close to visible native pixels to prevent hanging tabs.
    mask = (canvas[:,:,3]>.8).astype("uint8")
    r = max(3,pad//15)
    bridge = np.zeros_like(mask)
    for shape in [(1,2*r+1),(2*r+1,1)]:
        bridge |= cv2.morphologyEx(mask,cv2.MORPH_CLOSE,np.ones(shape,"uint8"))
    distance = cv2.distanceTransform(1-mask,cv2.DIST_L2,3)
    strength = np.maximum(bridge,np.clip((4-distance)*.5,0,1))
    amount = strength*(1-canvas[:,:,3])
    exposure = support[:,:,3]*amount
    canvas += support*amount[:,:,None]
    canvas[:,:,:3] /= np.maximum(canvas[:,:,3:],1e-6)
    return Image.fromarray(np.uint8(np.clip(canvas*255+.5,0,255))),int((exposure>.5).sum()),damped
