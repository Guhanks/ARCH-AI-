# AI Exterior Architect: check a delivered model inside SketchUp.
# Written from the public Ruby API documentation. It has never been run in SketchUp itself.
require 'sketchup.rb'
require 'extensions.rb'

module AIExteriorArchitect
  module Checker
    unless file_loaded?(__FILE__)
      extension = SketchupExtension.new('AI Exterior Architect Checker', 'aiea_checker/main')
      extension.description = 'Compares the open model with the component list in its delivery package.'
      extension.version = '1.0.0'
      Sketchup.register_extension(extension, true)
      file_loaded(__FILE__)
    end
  end
end
