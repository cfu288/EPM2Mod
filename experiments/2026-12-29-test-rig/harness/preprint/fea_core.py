"""Voxel finite elements for the stiffness check: every body is filled into one regular grid of cubes (trilinear hex
elements, scikit-fem), so parts that touch share nodes (a bonded joint) and nothing else has to be meshed.
Solved with conjugate gradients and an algebraic multigrid preconditioner (pyamg)."""
import numpy as np
import pyamg
import scipy.sparse.linalg as spla
import trimesh
from skfem import Basis, BilinearForm, ElementHex1, ElementVector, MeshHex, asm
from skfem.helpers import ddot, eye, sym_grad, trace


def voxelize(meshes: dict, pitch: float, origin_z: float) -> tuple[np.ndarray, np.ndarray, list[str]]:
    """Label grid (-1 empty, else the body's index) over all bodies' bounds; cell centres tested inside each body."""
    names = list(meshes)
    lo = np.min([m.bounds[0] for m in meshes.values()], axis=0) - pitch
    hi = np.max([m.bounds[1] for m in meshes.values()], axis=0) + pitch
    lo[2] = origin_z
    n = np.ceil((hi - lo) / pitch).astype(int)
    L = -np.ones(n, np.int16)
    for k, nm in enumerate(names):
        m = meshes[nm]
        i0 = np.maximum(np.floor((m.bounds[0] - lo) / pitch).astype(int), 0)
        i1 = np.minimum(np.ceil((m.bounds[1] - lo) / pitch).astype(int) + 1, n)
        idx = np.stack(np.meshgrid(*[np.arange(a, b) for a, b in zip(i0, i1)], indexing="ij"), -1).reshape(-1, 3)
        c = lo + (idx + 0.5) * pitch
        inside = m.contains(c)
        sel = idx[inside]
        free = L[sel[:, 0], sel[:, 1], sel[:, 2]] < 0
        L[sel[free, 0], sel[free, 1], sel[free, 2]] = k
    return L, lo, names


def separate(L: np.ndarray, names: list[str], pairs: list[tuple[str, str]]) -> None:
    """For each (a, b): drop b's cells that touch a's (6-neighbours), so a and b are not bonded across a thin gap."""
    for a, b in pairs:
        ia, ib = names.index(a), names.index(b)
        A = L == ia
        near = np.zeros_like(A)
        for ax in range(3):
            near |= np.roll(A, 1, ax) | np.roll(A, -1, ax)
        L[(L == ib) & near] = -1


def hex_mesh(L: np.ndarray, lo: np.ndarray, pitch: float):
    cells = np.argwhere(L >= 0)
    ref = MeshHex.init_tensor(np.array([0.0, 1.0]), np.array([0.0, 1.0]), np.array([0.0, 1.0]))
    corner = np.rint(ref.p[:, ref.t[:, 0]].T).astype(int)                     # skfem's local corner order
    allc = (cells[:, None, :] + corner[None, :, :]).reshape(-1, 3)
    keys, inv = np.unique(allc, axis=0, return_inverse=True)
    t = inv.reshape(len(cells), 8).T
    p = (lo[:, None] + keys.T * pitch)
    return MeshHex(p, t), L[cells[:, 0], cells[:, 1], cells[:, 2]]


def solve(m: MeshHex, E: np.ndarray, nu: float, fixed: np.ndarray, f_nodes, rigid: list | None = None):
    """E: per element (MPa). fixed: bool per node. f_nodes: (n_nodes, 3) nodal forces (N), or a list of them (one
    assembly and one preconditioner for all). Returns (n_nodes, 3) mm, or a list."""
    many = isinstance(f_nodes, list)
    fl = f_nodes if many else [f_nodes]
    e = ElementVector(ElementHex1())
    ib = Basis(m, e, intorder=2)
    lam = E * nu / ((1 + nu) * (1 - 2 * nu))
    mu = E / (2 * (1 + nu))
    nq = ib.X.shape[-1]

    @BilinearForm
    def elast(u, v, w):
        T = sym_grad(u)
        return ddot(2.0 * w["mu"] * T + w["lam"] * eye(trace(T), 3), sym_grad(v))

    K = asm(elast, ib, lam=np.repeat(lam[:, None], nq, 1), mu=np.repeat(mu[:, None], nq, 1))
    nd = ib.nodal_dofs                                                        # (3, n_nodes)
    # rigid groups (each a bool mask of nodes): their nodes move as one rigid body, u = a + w x (x - c), so a part taken
    # as rigid is exactly rigid, however thin it is in the cell grid. T maps the reduced unknowns to every dof.
    from scipy.sparse import coo_matrix
    n = m.p.shape[1]
    in_rigid = np.zeros(n, bool)
    for g in rigid or []:
        in_rigid |= g
    free_nodes = np.where(~in_rigid & ~fixed)[0]
    rows, cols, vals = [], [], []
    col = 0
    for c in range(3):
        rows.append(nd[c, free_nodes]); cols.append(col + np.arange(len(free_nodes)) * 3 + c); vals.append(np.ones(len(free_nodes)))
    col += 3 * len(free_nodes)
    for g in rigid or []:
        idx = np.where(g & ~fixed)[0]
        r = m.p[:, idx] - m.p[:, idx].mean(axis=1, keepdims=True)
        for c in range(3):                                                    # translation
            rows.append(nd[c, idx]); cols.append(np.full(len(idx), col + c)); vals.append(np.ones(len(idx)))
        # rotation w: u = w x r -> ux = wy rz - wz ry, uy = wz rx - wx rz, uz = wx ry - wy rx
        for (c, k, sign, comp) in ((0, 1, 1, 2), (0, 2, -1, 1), (1, 2, 1, 0), (1, 0, -1, 2), (2, 0, 1, 1), (2, 1, -1, 0)):
            rows.append(nd[c, idx]); cols.append(np.full(len(idx), col + 3 + k)); vals.append(sign * r[comp])
        col += 6
    T = coo_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))), shape=(K.shape[0], col)).tocsr()
    A = (T.T @ K @ T).tocsr()
    I = None
    # near-nullspace for elasticity: the six rigid-body modes, so the multigrid converges with stiff inserts
    X = m.p
    Bfull = np.zeros((K.shape[0], 6))
    for c in range(3):
        Bfull[nd[c], c] = 1.0
    for k, (a_, b_) in enumerate(((0, 1), (1, 2), (2, 0))):
        Bfull[nd[a_], 3 + k] = -X[b_]
        Bfull[nd[b_], 3 + k] = X[a_]
    Bred = np.linalg.lstsq((T.T @ T).toarray(), T.T @ Bfull, rcond=None)[0] if col < 3000 else None
    if Bred is None:  # T has orthonormal-ish free columns: project by least squares on the free part, rigid part by T^T
        TtT = (T.T @ T).tocsc()
        from scipy.sparse.linalg import splu
        Bred = splu(TtT).solve(T.T @ Bfull)
    ml = pyamg.smoothed_aggregation_solver(A, B=Bred)
    M = ml.aspreconditioner()
    out = []
    for fn in fl:
        f = np.zeros(K.shape[0])
        for c in range(3):
            f[nd[c]] = fn[:, c]
        x, info = spla.cg(A, T.T @ f, M=M, rtol=1e-8, maxiter=2000)
        assert info == 0, f"CG did not converge ({info})"
        u = T @ x
        out.append(np.stack([u[nd[c]] for c in range(3)], 1))
    return out if many else out[0]


def cantilever(t: float, pitch: float, E: float = 1330.0, nu: float = 0.38, L_: float = 100.0, b: float = 10.0, F: float = 10.0) -> dict:
    """Validation: a t x b cantilever, L_ long, fixed at X 0, tip load F: FEA tip deflection against Timoshenko."""
    box = trimesh.creation.box([L_, b, t])
    box.apply_translation([L_ / 2, 0, t / 2])
    L, lo, names = voxelize({"beam": box}, pitch, 0.0)
    m, mat = hex_mesh(L, lo, pitch)
    fixed = m.p[0] <= lo[0] + pitch * 1.01 + 1e-9
    fixed &= m.p[0] <= m.p[0].min() + 1e-9
    tip = np.isclose(m.p[0], m.p[0].max())
    fn = np.zeros((m.p.shape[1], 3))
    fn[tip, 2] = -F / tip.sum()
    U = solve(m, np.full(m.t.shape[1], E), nu, fixed, fn)
    Lr = m.p[0].max() - m.p[0].min()
    I = b * t ** 3 / 12
    G = E / (2 * (1 + nu))
    ref = F * Lr ** 3 / (3 * E * I) + F * Lr / (G * b * t * 5 / 6)
    d = -U[tip, 2].mean()
    return {"t_mm": t, "pitch_mm": pitch, "fea_mm": round(float(d), 4), "timoshenko_mm": round(float(ref), 4), "error_pct": round(100 * (d / ref - 1), 1)}


def components_without_support(m: MeshHex, fixed: np.ndarray) -> list[int]:
    """Cell-connected pieces of the mesh with no fixed node: their element counts (each would float)."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    ne = m.t.shape[1]
    rows = np.repeat(np.arange(ne), 8)
    g = coo_matrix((np.ones(ne * 8), (rows, m.t.T.ravel())), shape=(ne, m.p.shape[1])).tocsr()
    adj = (g @ g.T).tocsr()
    n, lab = connected_components(adj, directed=False)
    fixed_el = np.zeros(ne, bool)
    fixed_el[np.unique(np.nonzero(g[:, np.where(fixed)[0]])[0])] = True
    out = []
    for c in range(n):
        if not fixed_el[lab == c].any():
            out.append(int((lab == c).sum()))
    return out
