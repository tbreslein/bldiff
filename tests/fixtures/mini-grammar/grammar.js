module.exports = grammar({
  name: 'mini',

  extras: $ => [/\s/],

  rules: {
    source_file: $ => repeat($.function_declaration),

    function_declaration: $ => seq(
      'fn',
      field('name', $.identifier),
      '{',
      repeat($.statement),
      '}',
    ),

    statement: $ => seq($.identifier, ';'),

    identifier: $ => /[a-zA-Z_][a-zA-Z0-9_]*/,
  },
});
