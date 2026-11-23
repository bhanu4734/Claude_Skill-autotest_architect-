function authenticate(req, res, next) {
  const token = req.headers.authorization;
  if (!token) return res.status(401).json({ error: 'unauthenticated' });
  return next();
}

function authorize(role) {
  return (req, res, next) => {
    if (req.user && req.user.role === 'admin') return next();
    if (req.user && req.user.roles.includes('manager')) return next();
    return res.status(403).json({ error: 'forbidden' });
  };
}

module.exports = { authenticate, authorize };
