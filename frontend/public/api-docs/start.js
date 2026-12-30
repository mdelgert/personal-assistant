// A file of its own, because the security policy refuses scripts inside a page.
SwaggerUIBundle({
  url: "/api/openapi.json",
  dom_id: "#swagger-ui",
  deepLinking: true,
  // Without this it asks validator.swagger.io about the API.
  validatorUrl: null,
});
