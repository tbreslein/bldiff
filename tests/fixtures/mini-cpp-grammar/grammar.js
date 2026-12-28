module.exports = grammar({
  name: 'minicpp',

  extras: $ => [/\s/],

  externals: $ => [$.bang],

  rules: {
    source_file: $ => repeat($.function_declaration),

    function_declaration: $ => seq(
      'fn',
      $.bang,
      field('name', $.identifier),
      '{',
      '}',
    ),

    identifier: $ => /[a-zA-Z_][a-zA-Z0-9_]*/,
  },
});
