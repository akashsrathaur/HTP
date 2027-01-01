// An operator can supply an external Firebase client configuration at native build time.
module.exports = ({ config }) => {
  const file = process.env.HTP_ANDROID_GOOGLE_SERVICES;
  if (!file) return config;
  return { ...config, android: { ...config.android, googleServicesFile: file } };
};
