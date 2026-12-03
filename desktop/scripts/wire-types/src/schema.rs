//! Translate the Serde derive model for the named desktop boundary.
use crate::catalog::Scope;
use quote::ToTokens;
use serde_derive_internals::{
    Ctxt, Derive,
    ast::{Container, Data, Field, Style},
    attr::{Name, TagType},
};
use syn::{
    DeriveInput, Expr, GenericArgument, Lit, PathArguments, Token, Type, punctuated::Punctuated,
};

pub struct Renderer<'a> {
    pub scope: Scope<'a>,
    pub input: bool,
}

impl Renderer<'_> {
    fn name<'a>(&self, name: &'a Name) -> &'a str {
        if self.input {
            name.deserialize_name()
        } else {
            name.serialize_name()
        }
    }

    fn field_name(&self, name: &str) -> String {
        if name.starts_with(|c: char| c.is_ascii_alphabetic() || c == '_')
            && name.chars().all(|c| c.is_ascii_alphanumeric() || c == '_')
        {
            name.into()
        } else {
            format!("{name:?}")
        }
    }

    fn ty(&self, ty: &Type) -> String {
        match ty {
            Type::Reference(r) => self.ty(&r.elem),
            Type::Tuple(t) => format!(
                "[{}]",
                t.elems
                    .iter()
                    .map(|x| self.ty(x))
                    .collect::<Vec<_>>()
                    .join(", ")
            ),
            Type::Array(a) => {
                let Expr::Lit(n) = &a.len else {
                    panic!("expected literal array length")
                };
                let Lit::Int(n) = &n.lit else {
                    panic!("expected integer length")
                };
                format!(
                    "[{}]",
                    vec![self.ty(&a.elem); n.base10_parse().unwrap()].join(", ")
                )
            }
            Type::Path(p) => {
                let path = &p.path;
                let last = path.segments.last().unwrap();
                let args: Vec<_> = match &last.arguments {
                    PathArguments::AngleBracketed(a) => a
                        .args
                        .iter()
                        .map(|arg| match arg {
                            GenericArgument::Type(t) => self.ty(t),
                            _ => panic!("unsupported generic argument in {}", ty.to_token_stream()),
                        })
                        .collect(),
                    PathArguments::None => vec![],
                    _ => panic!("unsupported type {}", ty.to_token_stream()),
                };
                let ident = last.ident.to_string();
                match ident.as_str() {
                    "bool" => "boolean".into(),
                    "ChessModelId" | "String" | "str" => "string".into(),
                    "u8" | "u16" | "u32" | "u64" | "usize" | "i32" | "i64" => "number".into(),
                    "Vec" => format!("Array<{}>", args[0]),
                    "Option" => format!("{} | null", args[0]),
                    "Box" => args[0].clone(),
                    _ => {
                        let name = self.scope.resolve(path);
                        if args.is_empty() || ident == "EngineTelemetry" {
                            name
                        } else {
                            format!("{name}<{}>", args.join(", "))
                        }
                    }
                }
            }
            _ => panic!("unsupported wire type {}", ty.to_token_stream()),
        }
    }

    fn properties(&self, fields: &[Field], defaulted: bool, mut props: Vec<String>) -> String {
        for f in fields {
            let skipped = if self.input {
                f.attrs.skip_deserializing()
            } else {
                f.attrs.skip_serializing()
            };
            if skipped {
                continue;
            }
            assert!(
                !f.attrs.flatten()
                    && if self.input {
                        f.attrs.deserialize_with().is_none()
                    } else {
                        f.attrs.serialize_with().is_none()
                    },
                "custom wire field {}",
                f.member.to_token_stream()
            );
            let mut ty = self.ty(f.ty);
            let mut optional = "";
            if self.input {
                if defaulted || !f.attrs.default().is_none() || ty.ends_with(" | null") {
                    optional = "?";
                }
            } else if let Some(skip) = f.attrs.skip_serializing_if() {
                assert_eq!(skip.path.to_token_stream().to_string(), "Option :: is_none");
                ty = ty.strip_suffix(" | null").expect("optional output").into();
                optional = "?";
            }
            props.push(format!(
                "{}{optional}: {ty}",
                self.field_name(self.name(f.attrs.name()))
            ));
        }
        if props.len() <= 3 {
            format!("{{ {} }}", props.join("; "))
        } else {
            format!("{{\n  {};\n}}", props.join(";\n  "))
        }
    }

    pub fn render(&self, input: &DeriveInput) -> String {
        let expected = if self.input {
            "Deserialize"
        } else {
            "Serialize"
        };
        assert!(
            input
                .attrs
                .iter()
                .filter(|a| a.path().is_ident("derive"))
                .any(|a| a
                    .parse_args_with(Punctuated::<syn::Path, Token![,]>::parse_terminated)
                    .unwrap()
                    .iter()
                    .any(|p| p.segments.last().unwrap().ident == expected)),
            "{} uses a custom {expected} implementation. Select its wire declaration.",
            input.ident
        );
        let ctxt = Ctxt::new();
        let container = Container::from_ast(
            &ctxt,
            input,
            if self.input {
                Derive::Deserialize
            } else {
                Derive::Serialize
            },
        );
        ctxt.check().unwrap();
        let container = container.unwrap();
        assert!(
            !container.attrs.transparent()
                && container.attrs.type_into().is_none()
                && container.attrs.type_from().is_none()
                && container.attrs.type_try_from().is_none(),
            "custom representation: {}",
            input.ident
        );
        match container.data {
            Data::Struct(Style::Struct, fields) => {
                self.properties(&fields, !container.attrs.default().is_none(), vec![])
            }
            Data::Enum(variants) => {
                let mut cases = vec![];
                for v in variants {
                    let skipped = if self.input {
                        v.attrs.skip_deserializing()
                    } else {
                        v.attrs.skip_serializing()
                    };
                    if skipped {
                        continue;
                    }
                    assert!(
                        !v.attrs.untagged()
                            && if self.input {
                                v.attrs.deserialize_with().is_none()
                            } else {
                                v.attrs.serialize_with().is_none()
                            }
                    );
                    let name = self.name(v.attrs.name());
                    match container.attrs.tag() {
                        TagType::External => {
                            cases.push(match v.style {
                                Style::Unit => format!("{name:?}"),
                                Style::Newtype => format!(
                                    "{{ {}: {} }}",
                                    self.field_name(name),
                                    self.ty(v.fields[0].ty)
                                ),
                                Style::Struct => format!(
                                    "{{ {}: {} }}",
                                    self.field_name(name),
                                    self.properties(&v.fields, false, vec![])
                                ),
                                Style::Tuple => panic!("unsupported tuple variant {name}"),
                            });
                        }
                        TagType::Internal { tag } => {
                            assert!(matches!(v.style, Style::Struct | Style::Unit));
                            // NoPending has no inhabitants in four game specializations.
                            if !v.fields.iter().any(|field| self.ty(field.ty) == "never") {
                                cases.push(self.properties(
                                    &v.fields,
                                    false,
                                    vec![format!("{}: {name:?}", self.field_name(tag))],
                                ));
                            }
                        }
                        _ => panic!("unsupported enum representation for {}", input.ident),
                    }
                }
                if cases.is_empty() {
                    "never".into()
                } else {
                    cases.join("\n  | ")
                }
            }
            _ => panic!("unsupported struct representation for {}", input.ident),
        }
    }
}
